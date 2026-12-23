import java.io.IOException;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;

import javax.lang.model.element.Modifier;
import javax.tools.*;

import com.sun.source.tree.*;
import com.sun.source.util.*;

/** Run with JDK 17+ from the repository root. Reads the index, worktree, or commit blobs through Git. */
public class CheckJavaParameters {

    private record Finding(long first, long last, long line, String methodName, String parameterName, boolean privateMethod) {
    }

    private static String git(List<String> arguments) throws Exception {
        List<String> command = new ArrayList<>(List.of("git"));
        command.addAll(arguments);
        Process process = new ProcessBuilder(command).redirectError(ProcessBuilder.Redirect.INHERIT).start();
        String output = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
        if (process.waitFor() != 0) {
            throw new IOException("Git command failed: " + command);
        }

        return output;
    }

    private static String commit(String ref) throws Exception {
        return git(List.of("rev-parse", "--verify", "--end-of-options", ref + "^{commit}")).strip();
    }

    private static List<String> diffArguments(List<String> args) throws Exception {
        int separator = args.indexOf("--");
        List<String> mode = separator < 0 ? args : args.subList(0, separator);
        List<String> command;
        if (mode.isEmpty()) {
            command = new ArrayList<>(List.of("diff", "--cached"));
        } else if (mode.size() == 1 && mode.get(0).equals("--worktree")) {
            command = new ArrayList<>(List.of("diff", "HEAD"));
        } else if (mode.size() == 2 && mode.get(0).equals("--commit")) {
            command = new ArrayList<>(List.of("diff-tree", "-r", "--root", "--no-commit-id", "--diff-merges=first-parent", commit(mode.get(1))));
        } else if (mode.size() == 3 && mode.get(0).equals("--between")) {
            command = new ArrayList<>(List.of("diff", commit(mode.get(1)), commit(mode.get(2))));
        } else {
            throw new IllegalArgumentException("Usage: java CheckJavaParameters.java [--all | --worktree | --commit REF | --between BASE TIP] [-- PATH...]");
        }

        command.addAll(List.of("--raw", "-z", "--no-abbrev", "--find-renames", "--diff-filter=AMRT", "--"));
        command.addAll(separator < 0 ? List.of("*.java") : args.subList(separator + 1, args.size()));
        return command;
    }

    private static boolean possibleOverride(ClassTree owner, MethodTree method) {
        if (method.getReturnType() == null || method.getModifiers().getFlags().contains(Modifier.PRIVATE) || method.getModifiers().getFlags().contains(Modifier.STATIC)) {
            return false;
        }

        for (AnnotationTree annotation : method.getModifiers().getAnnotations()) {
            if (Set.of("Override", "java.lang.Override").contains(annotation.getAnnotationType().toString())) {
                return true;
            }
        }

        // Parsing alone cannot resolve inherited methods from the project classpath.
        return owner.getExtendsClause() != null || !owner.getImplementsClause().isEmpty() || (method.getName().contentEquals("equals") && method.getParameters().size() == 1);
    }

    private static boolean fixedEntryPoint(ClassTree owner, MethodTree method) {
        // Compact record constructors implicitly assign every component after the source body.
        if (owner.getKind() == Tree.Kind.RECORD && method.getReturnType() == null) {
            return true;
        }

        Set<Modifier> flags = method.getModifiers().getFlags();
        return method.getName().contentEquals("main") && flags.contains(Modifier.PUBLIC) && flags.contains(Modifier.STATIC) && method.getReturnType().toString().equals("void")
               && method.getParameters().size() == 1 && Set.of("String[]", "java.lang.String[]").contains(method.getParameters().get(0).getType().toString());
    }

    private static void inspectType(ClassTree type, String parent, CompilationUnitTree unit, SourcePositions positions, Set<String> previous, Set<String> signatures,
                                    List<Finding> findings, boolean pr) {
        String owner = parent + type.getSimpleName();
        TreeScanner<Void, Void> locals = new TreeScanner<>() {

            private int index;

            @Override
            public Void visitClass(ClassTree nested, Void unused) {
                String nestedParent = owner + ".$" + ++index;
                if (nested.getSimpleName().length() != 0) {
                    nestedParent += ".";
                }

                inspectType(nested, nestedParent, unit, positions, previous, signatures, findings, true);
                return null;
            }
        };

        for (Tree member : type.getMembers()) {
            if (member instanceof ClassTree nested) {
                inspectType(nested, owner + ".", unit, positions, previous, signatures, findings, pr);
                continue;
            }

            if (member instanceof MethodTree method) {
                inspectMethod(type, owner, method, unit, positions, previous, signatures, findings);
            }

            if (pr) {
                locals.scan(member, null);
            }
        }
    }

    private static void inspectMethod(ClassTree type, String owner, MethodTree method, CompilationUnitTree unit, SourcePositions positions, Set<String> previous,
                                      Set<String> signatures, List<Finding> findings) {
        String name = owner + "." + method.getName();
        String signature = name + method.getTypeParameters() + "(" + method.getParameters() + "):" + method.getReturnType();
        signatures.add(signature);
        if (previous == null || previous.contains(signature) || method.getBody() == null || method.getParameters().isEmpty() || possibleOverride(type, method)
            || fixedEntryPoint(type, method)) {
            return;
        }

        Set<String> referenced = new HashSet<>();
        new TreeScanner<Void, Void>() {

            @Override
            public Void visitIdentifier(IdentifierTree identifier, Void unused) {
                referenced.add(identifier.getName().toString());
                return null;
            }

            @Override
            public Void visitMethodInvocation(MethodInvocationTree invocation, Void unused) {
                if (invocation.getMethodSelect() instanceof MemberSelectTree selector) {
                    scan(selector.getExpression(), unused);
                }

                return scan(invocation.getArguments(), unused);
            }

            @Override
            public Void visitVariable(VariableTree variable, Void unused) {
                return scan(variable.getInitializer(), unused);
            }

            @Override
            public Void visitNewClass(NewClassTree instance, Void unused) {
                scan(instance.getEnclosingExpression(), unused);
                scan(instance.getArguments(), unused);
                return scan(instance.getClassBody(), unused);
            }

            @Override
            public Void visitNewArray(NewArrayTree array, Void unused) {
                scan(array.getDimensions(), unused);
                return scan(array.getInitializers(), unused);
            }

            @Override
            public Void visitTypeCast(TypeCastTree cast, Void unused) {
                return scan(cast.getExpression(), unused);
            }

            @Override
            public Void visitInstanceOf(InstanceOfTree check, Void unused) {
                return scan(check.getExpression(), unused);
            }
        }.scan(method.getBody(), null);

        LineMap lines = unit.getLineMap();
        long start = positions.getStartPosition(unit, method);
        long bodyStart = positions.getStartPosition(unit, method.getBody());
        boolean privateMethod = method.getReturnType() != null && method.getModifiers().getFlags().contains(Modifier.PRIVATE);
        for (VariableTree parameter : method.getParameters()) {
            String parameterName = parameter.getName().toString();
            if (!referenced.contains(parameterName)) {
                long line = lines.getLineNumber(positions.getStartPosition(unit, parameter));
                findings.add(new Finding(lines.getLineNumber(start), lines.getLineNumber(bodyStart - 1), line, name, parameterName, privateMethod));
            }
        }
    }

    private static void inspectReturns(CompilationUnitTree unit, SourcePositions positions, List<Finding> findings) {
        Set<String> methods = new HashSet<>();
        Set<String> ignored = new HashSet<>();
        Set<String> skip = new HashSet<>();
        new TreePathScanner<Void, Void>() {

            @Override
            public Void visitMethod(MethodTree method, Void unused) {
                String name = method.getName().toString();
                if (!methods.add(name)) {
                    skip.add(name);
                }

                return super.visitMethod(method, unused);
            }

            @Override
            public Void visitMemberReference(MemberReferenceTree reference, Void unused) {
                skip.add(reference.getName().toString());
                return super.visitMemberReference(reference, unused);
            }

            @Override
            public Void visitMethodInvocation(MethodInvocationTree call, Void unused) {
                ExpressionTree select = call.getMethodSelect();
                String name = select.toString();
                if (select instanceof MemberSelectTree member) {
                    name = member.getIdentifier().toString();
                    String receiver = member.getExpression().toString();
                    if (!receiver.equals("this")) {
                        skip.add(name);
                    }
                }

                Tree parent = getCurrentPath().getParentPath().getLeaf();
                if (parent instanceof ExpressionStatementTree) {
                    ignored.add(name);
                } else {
                    skip.add(name);
                }

                return super.visitMethodInvocation(call, unused);
            }
        }.scan(unit, null);

        ignored.removeAll(skip);
        for (Tree declaration : unit.getTypeDecls()) {
            if (declaration instanceof ClassTree type) {
                collectIgnoredReturns(type, ignored, positions, unit, findings);
            }
        }
    }

    private static void collectIgnoredReturns(ClassTree type, Set<String> ignored, SourcePositions positions, CompilationUnitTree unit, List<Finding> findings) {
        LineMap lines = unit.getLineMap();
        for (Tree member : type.getMembers()) {
            if (!(member instanceof MethodTree method)) {
                continue;
            }

            String methodName = method.getName().toString();
            if (!ignored.contains(methodName)) {
                continue;
            }

            Tree result = method.getReturnType();
            boolean privateMethod = method.getModifiers().getFlags().contains(Modifier.PRIVATE);
            if (!privateMethod || result == null || result.toString().equals("void")) {
                continue;
            }

            long line = lines.getLineNumber(positions.getStartPosition(unit, result));
            String name = type.getSimpleName() + "." + methodName;
            findings.add(new Finding(line, line, line, name, "", true));
        }
    }

    private static Set<String> inspectSource(String source, String label, Set<String> previous, List<Finding> findings, boolean pr) throws Exception {
        JavaFileObject file = new SimpleJavaFileObject(URI.create("string:///Source.java"), JavaFileObject.Kind.SOURCE) {

            @Override
            public CharSequence getCharContent(boolean ignoreEncodingErrors) {
                return source;
            }
        };

        DiagnosticCollector<JavaFileObject> diagnostics = new DiagnosticCollector<>();
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        Set<String> signatures = new HashSet<>();
        try (StandardJavaFileManager manager = compiler.getStandardFileManager(diagnostics, null, StandardCharsets.UTF_8)) {
            JavacTask parser = (JavacTask) compiler.getTask(null, manager, diagnostics, List.of("-proc:none"), null, List.of(file));
            for (CompilationUnitTree unit : parser.parse()) {
                SourcePositions positions = Trees.instance(parser).getSourcePositions();
                if (pr && previous != null) {
                    inspectReturns(unit, positions, findings);
                }

                for (Tree declaration : unit.getTypeDecls()) {
                    if (declaration instanceof ClassTree type) {
                        inspectType(type, "", unit, positions, previous, signatures, findings, pr);
                    }
                }
            }

            for (Diagnostic<?> diagnostic : diagnostics.getDiagnostics()) {
                if (diagnostic.getKind() == Diagnostic.Kind.ERROR) {
                    throw new IOException(label + ":" + diagnostic.getLineNumber() + ": " + diagnostic.getMessage(Locale.ROOT));
                }
            }
        }

        return signatures;
    }

    private static Set<String> inspect(String blob, String path, Set<String> previous, List<Finding> findings, boolean pr) throws Exception {
        String source = git(List.of("cat-file", "blob", blob));
        return inspectSource(source, path + " (" + blob + ")", previous, findings, pr);
    }

    private static void emitFindings(String path, List<Finding> findings, boolean pr) {
        for (Finding finding : findings) {
            if (pr) {
                System.out.print(path + "\0" + finding.first() + "\0" + finding.last() + "\0" + finding.line() + "\0" + finding.methodName() + "\0" + finding.parameterName() + "\0"
                                 + finding.privateMethod() + "\0");
            } else {
                System.out.println(path + ":" + finding.line() + ": " + finding.methodName() + ": remove unused parameter '" + finding.parameterName()
                                   + "' from the signature and callers, or use it in the operation that needs it.");
            }
        }
    }

    private static int check(List<String> args, boolean pr) throws Exception {
        int separator = args.indexOf("--");
        List<String> mode = separator < 0 ? args : args.subList(0, separator);
        boolean worktree = mode.size() == 1 && mode.get(0).equals("--worktree");

        boolean all = mode.equals(List.of("--all"));
        String[] fields = all ? new String[0] : git(diffArguments(args)).split("\0");
        int checked = 0;
        int count = 0;
        Set<String> seen = new HashSet<>();
        for (int i = 0; i < fields.length && !fields[i].isEmpty();) {
            String[] entry = fields[i++].split(" ");
            String oldPath = fields[i++];
            String path = entry[4].startsWith("R") ? fields[i++] : oldPath;
            if (!path.endsWith(".java") || !entry[1].startsWith("100")) {
                continue;
            }

            seen.add(path);
            checked++;
            List<Finding> findings = new ArrayList<>();
            boolean hadJavaSource = entry[0].startsWith(":100") && oldPath.endsWith(".java");
            Set<String> previous = hadJavaSource ? inspect(entry[2], oldPath, null, findings, pr) : Set.of();
            if (worktree) {
                Path file = Path.of(path);
                if (!Files.isRegularFile(file) || !file.toRealPath().equals(file.toAbsolutePath())) {
                    continue;
                }

                inspectSource(Files.readString(file, StandardCharsets.UTF_8), path, previous, findings, pr);
            } else {
                inspect(entry[3], path, previous, findings, pr);
            }

            emitFindings(path, findings, pr);
            count += findings.size();
        }

        if (worktree || all) {
            List<String> paths = new ArrayList<>(List.of("ls-files", "--others", "--exclude-standard", "-z"));
            if (all) {
                paths.add("--cached");
            }

            paths.add("--");
            paths.addAll(separator < 0 ? List.of("*.java") : args.subList(separator + 1, args.size()));
            String[] candidates = git(paths).split("\0");
            for (String path : candidates) {
                if (!path.endsWith(".java") || !seen.add(path)) {
                    continue;
                }

                Path file = Path.of(path);
                if (!Files.isRegularFile(file) || !file.toRealPath().equals(file.toAbsolutePath())) {
                    continue;
                }

                checked++;
                List<Finding> findings = new ArrayList<>();
                inspectSource(Files.readString(file, StandardCharsets.UTF_8), path, Set.of(), findings, pr);
                emitFindings(path, findings, pr);
                count += findings.size();
            }
        }

        if (pr) {
            return 0;
        }

        System.out.println("Checked " + checked + " Java file(s); " + count + " unused parameter(s).");
        return count == 0 ? 0 : 1;
    }

    public static void main(String[] args) {
        try {
            List<String> arguments = Arrays.asList(args);
            boolean pr = !arguments.isEmpty() && arguments.get(0).equals("--pr-candidates");
            System.exit(check(pr ? arguments.subList(1, arguments.size()) : arguments, pr));
        } catch (Exception error) {
            System.err.println(error.getMessage());
            System.exit(2);
        }
    }
}
