import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Deque;
import java.util.HashMap;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.lang.model.element.Modifier;
import javax.tools.Diagnostic;
import javax.tools.DiagnosticCollector;
import javax.tools.JavaCompiler;
import javax.tools.JavaFileObject;
import javax.tools.StandardJavaFileManager;
import javax.tools.ToolProvider;

import com.sun.source.tree.AnnotationTree;
import com.sun.source.tree.BinaryTree;
import com.sun.source.tree.BlockTree;
import com.sun.source.tree.CaseTree;
import com.sun.source.tree.CatchTree;
import com.sun.source.tree.ClassTree;
import com.sun.source.tree.CompilationUnitTree;
import com.sun.source.tree.ConditionalExpressionTree;
import com.sun.source.tree.DoWhileLoopTree;
import com.sun.source.tree.EnhancedForLoopTree;
import com.sun.source.tree.ExpressionStatementTree;
import com.sun.source.tree.ExpressionTree;
import com.sun.source.tree.ForLoopTree;
import com.sun.source.tree.IdentifierTree;
import com.sun.source.tree.IfTree;
import com.sun.source.tree.ImportTree;
import com.sun.source.tree.LambdaExpressionTree;
import com.sun.source.tree.LiteralTree;
import com.sun.source.tree.MemberReferenceTree;
import com.sun.source.tree.MemberSelectTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.MethodTree;
import com.sun.source.tree.NewClassTree;
import com.sun.source.tree.ParameterizedTypeTree;
import com.sun.source.tree.ParenthesizedTree;
import com.sun.source.tree.StatementTree;
import com.sun.source.tree.ThrowTree;
import com.sun.source.tree.Tree;
import com.sun.source.tree.TypeCastTree;
import com.sun.source.tree.UnaryTree;
import com.sun.source.tree.VariableTree;
import com.sun.source.tree.WhileLoopTree;
import com.sun.source.util.JavacTask;
import com.sun.source.util.SourcePositions;
import com.sun.source.util.TreeScanner;
import com.sun.source.util.Trees;

class CheckJavaLayout {

    private static final Pattern     STATIC_MODIFIER = Pattern.compile("\\bstatic\\b");

    private static final Pattern     FINAL_MODIFIER  = Pattern.compile("\\bfinal\\b");

    private static final Pattern     VAR_KEYWORD     = Pattern.compile("\\bvar\\b");

    private static final Set<String> PRINT_METHODS   = Set.of("print", "println", "printf");

    private static final Set<String> MESSAGE_METHODS = Set.of("getMessage", "getLocalizedMessage", "toString");

    private static final Pattern     LOGGER_NAME     = Pattern.compile("(?i)log(ger)?");

    private static final String      RESOURCE_PATH   = "Load test files with getClass().getResource(...) or getResourceAsStream(...). "
                                                       + "Paths from the working directory or user.dir break outside the module directory.";

    public static void main(String[] args) throws IOException {
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        DiagnosticCollector<JavaFileObject> diagnostics = new DiagnosticCollector<>();
        try (StandardJavaFileManager files = compiler.getStandardFileManager(diagnostics, null, StandardCharsets.UTF_8)) {
            JavacTask parser = (JavacTask) compiler.getTask(null, files, diagnostics, List.of("-proc:none"), null, files.getJavaFileObjectsFromStrings(Arrays.asList(args)));
            SourcePositions positions = Trees.instance(parser).getSourcePositions();
            for (CompilationUnitTree unit : parser.parse()) {
                reportLayout(unit, positions);
            }

            boolean parseFailed = false;
            for (Diagnostic<? extends JavaFileObject> diagnostic : diagnostics.getDiagnostics()) {
                if (diagnostic.getKind() == Diagnostic.Kind.ERROR) {
                    JavaFileObject source = diagnostic.getSource();
                    String name = source == null ? "Java source" : source.getName();
                    System.err.println(name + ":" + diagnostic.getLineNumber() + ": " + diagnostic.getMessage(Locale.ROOT));
                    parseFailed = true;
                }
            }

            if (parseFailed) {
                System.exit(2);
            }
        }
    }

    private static boolean isEnumConstant(ClassTree owner, VariableTree field, CompilationUnitTree unit, SourcePositions positions) {
        if (owner.getKind() != Tree.Kind.ENUM) {
            return false;
        }

        return field.getType() == null || positions.getEndPosition(unit, field.getType()) < 0;
    }

    private static boolean isRegularField(ClassTree owner, Tree tree, CompilationUnitTree unit, SourcePositions positions) {
        if (!(tree instanceof VariableTree field)) {
            return false;
        }

        if (owner.getKind() == Tree.Kind.RECORD && !field.getModifiers().getFlags().contains(Modifier.STATIC)) {
            return false;
        }

        return !isEnumConstant(owner, field, unit, positions);
    }

    private static boolean explicitStaticFinal(Tree tree, CompilationUnitTree unit, SourcePositions positions, String source) {
        if (!(tree instanceof VariableTree field) || field.getType() == null || !field.getModifiers().getFlags().containsAll(Set.of(Modifier.STATIC, Modifier.FINAL))) {
            return false;
        }

        int start = (int) positions.getStartPosition(unit, field);
        int type = (int) positions.getStartPosition(unit, field.getType());
        if (start < 0 || type <= start) {
            return false;
        }

        String modifiers = source.substring(start, type);
        return STATIC_MODIFIER.matcher(modifiers).find() && FINAL_MODIFIER.matcher(modifiers).find();
    }

    private static int importGroup(ImportTree imp, int jakartaGroup) {
        if (imp.isStatic()) {
            return 0;
        }

        String qualified = imp.getQualifiedIdentifier().toString();
        if (qualified.startsWith("java.")) {
            return 1;
        }

        if (qualified.startsWith("javax.")) {
            return 2;
        }

        if (qualified.startsWith("jakarta.")) {
            return jakartaGroup;
        }

        if (qualified.startsWith("org.")) {
            return 3;
        }

        if (qualified.startsWith("com.")) {
            return 4;
        }

        return 5;
    }

    private static void reportImports(CompilationUnitTree unit, SourcePositions positions, String sourceFile, String source) {
        List<? extends ImportTree> imports = unit.getImports();
        if (imports.isEmpty()) {
            return;
        }

        boolean seenOrgOrCom = false;
        int jakartaGroup = 2;
        for (ImportTree imp : imports) {
            if (imp.isStatic()) {
                continue;
            }

            String qualified = imp.getQualifiedIdentifier().toString();
            if (qualified.startsWith("org.") || qualified.startsWith("com.")) {
                seenOrgOrCom = true;
            } else if (qualified.startsWith("jakarta.") && seenOrgOrCom) {
                jakartaGroup = 5;
                break;
            }
        }

        long lastImportEnd = 0;
        for (ImportTree imp : imports) {
            long end = positions.getEndPosition(unit, imp);
            if (end > lastImportEnd) {
                lastImportEnd = end;
            }
        }

        String body = lastImportEnd > 0 && lastImportEnd <= source.length() ? source.substring((int) lastImportEnd) : source;
        ImportTree previous = null;
        int prevGroup = -1;
        for (ImportTree imp : imports) {
            String qualified = imp.getQualifiedIdentifier().toString();
            long start = positions.getStartPosition(unit, imp);
            long end = positions.getEndPosition(unit, imp);
            if (start < 0 || end <= start) {
                continue;
            }

            long first = unit.getLineMap().getLineNumber(start);
            long last = unit.getLineMap().getLineNumber(end - 1);
            if (!qualified.endsWith(".*")) {
                int dot = qualified.lastIndexOf('.');
                String simpleName = dot >= 0 ? qualified.substring(dot + 1) : qualified;
                if (!simpleName.isEmpty() && !Pattern.compile("\\b" + Pattern.quote(simpleName) + "\\b").matcher(body).find()) {
                    System.out.println(sourceFile + ":unused-import:" + first + ":" + last + ":" + qualified);
                }
            }

            int group = importGroup(imp, jakartaGroup);
            if (previous != null) {
                if (group < prevGroup) {
                    System.out.println(sourceFile + ":import-order:" + first + ":" + last + ":" + qualified);
                } else if (group > prevGroup) {
                    long prevStart = positions.getStartPosition(unit, previous);
                    long prevEnd = positions.getEndPosition(unit, previous);
                    if (prevStart >= 0 && prevEnd > prevStart) {
                        long pFirst = unit.getLineMap().getLineNumber(prevStart);
                        long pLast = unit.getLineMap().getLineNumber(prevEnd - 1);
                        System.out.println(sourceFile + ":import-gap:" + pFirst + ":" + pLast + ":" + first + ":" + last);
                    }
                }
            }

            previous = imp;
            prevGroup = group;
        }
    }

    private static class ArgumentMath {

        private static final Set<Tree.Kind> NUMERIC_OPERATORS = Set.of(Tree.Kind.MULTIPLY, Tree.Kind.DIVIDE, Tree.Kind.REMAINDER, Tree.Kind.MINUS);

        private final Set<String>           strings;

        private int                         operations;

        private boolean                     numeric;

        private boolean                     text;

        private ArgumentMath(Set<String> strings) {
            this.strings = strings;
        }

        private void inspect(ExpressionTree expression) {
            if (expression instanceof ParenthesizedTree parentheses) {
                inspect(parentheses.getExpression());
            } else if (expression instanceof TypeCastTree cast) {
                inspect(cast.getExpression());
            } else if (expression instanceof UnaryTree unary && (unary.getKind() == Tree.Kind.UNARY_MINUS || unary.getKind() == Tree.Kind.UNARY_PLUS)) {
                inspect(unary.getExpression());
            } else if (expression instanceof MethodInvocationTree) {
                operations++;
            } else if (expression instanceof IdentifierTree identifier) {
                text |= strings.contains(identifier.getName().toString());
            } else if (expression.getKind() == Tree.Kind.STRING_LITERAL) {
                text = true;
            } else if (expression instanceof BinaryTree binary) {
                if (NUMERIC_OPERATORS.contains(binary.getKind())) {
                    numeric = true;
                } else if (binary.getKind() != Tree.Kind.PLUS) {
                    return;
                }

                operations++;
                inspect(binary.getLeftOperand());
                inspect(binary.getRightOperand());
            }
        }

        private static int cost(ExpressionTree argument, Set<String> strings) {
            ArgumentMath math = new ArgumentMath(strings);
            math.inspect(argument);
            if (!math.numeric || math.text) {
                return 0;
            }

            return math.operations;
        }
    }

    private static boolean complexChoice(ConditionalExpressionTree choice) {
        class Branches extends TreeScanner<Void, Void> {
            boolean found;

            @Override
            public Void scan(Tree node, Void unused) {
                if (node == null || found || node instanceof LambdaExpressionTree || node instanceof ClassTree) {
                    return null;
                }

                switch (node.getKind()) {
                    case CONDITIONAL_EXPRESSION, CONDITIONAL_AND, CONDITIONAL_OR -> found = true;
                    default -> super.scan(node, unused);
                }
                return null;
            }
        }

        Branches branches = new Branches();
        choice.accept(branches, null);
        return branches.found;
    }

    private static boolean isMainMethod(MethodTree method) {
        Set<Modifier> flags = method.getModifiers().getFlags();
        return method.getName().contentEquals("main") && flags.contains(Modifier.PUBLIC) && flags.contains(Modifier.STATIC) && method.getReturnType() != null
               && "void".equals(method.getReturnType().toString()) && method.getParameters().size() == 1
               && Set.of("String[]", "java.lang.String[]").contains(method.getParameters().get(0).getType().toString());
    }

    private static void reportLayout(CompilationUnitTree unit, SourcePositions positions) throws IOException {
        String sourceFile = Path.of(unit.getSourceFile().toUri()).getFileName().toString();
        String source = unit.getSourceFile().getCharContent(true).toString();
        reportImports(unit, positions, sourceFile, source);

        String packageName = unit.getPackageName() == null ? "" : unit.getPackageName().toString();
        boolean cloudCanalWorker = packageName.startsWith("com.clougence.cloudcanal.") && (packageName + ".").contains(".worker.");
        boolean importsSneakyThrows = unit.getImports() //
            .stream()
            .anyMatch(tree -> tree.getQualifiedIdentifier().toString().equals("lombok.SneakyThrows") || tree.getQualifiedIdentifier().toString().equals("lombok.*"));
        boolean springCollectionUtils = unit.getImports() //
            .stream()
            .anyMatch(tree -> tree.getQualifiedIdentifier().toString().equals("org.springframework.util.CollectionUtils"));

        new TreeScanner<Void, Void>() {

            private Map<String, MethodTree> localMethods = Map.of();

            private final Deque<String> caughtNames    = new ArrayDeque<>();

            private Set<String>         strings        = new HashSet<>();

            private MethodTree          currentMethod;

            private boolean             inMainMethod   = false;

            private boolean             inTaskStart    = false;

            private boolean             inLambdaParams = false;

            @Override
            public Void visitMethod(MethodTree method, Void unused) {
                if (!isOverride(method)) {
                    rejectResolveName("method", method.getName(), method);
                }

                boolean prevMain = inMainMethod;
                boolean prevStart = inTaskStart;
                MethodTree previousMethod = currentMethod;
                Set<String> enclosingStrings = strings;
                strings = new HashSet<>();
                currentMethod = method;
                inMainMethod = isMainMethod(method);
                inTaskStart = cloudCanalWorker && "start".contentEquals(method.getName()) && method.getParameters().isEmpty();
                try {
                    return super.visitMethod(method, unused);
                } finally {
                    strings = enclosingStrings;
                    currentMethod = previousMethod;
                    inMainMethod = prevMain;
                    inTaskStart = prevStart;
                }
            }

            @Override
            public Void visitConditionalExpression(ConditionalExpressionTree choice, Void unused) {
                long start = positions.getStartPosition(unit, choice);
                long end = positions.getEndPosition(unit, choice);
                if (start >= 0 && end > start && (line(start) != line(end - 1) || complexChoice(choice))) {
                    reportSingle("complex-ternary", choice, "Keep a simple choice on one line. Name a compound condition or use an if statement.");
                }

                return super.visitConditionalExpression(choice, unused);
            }

            @Override
            public Void visitUnary(UnaryTree unary, Void unused) {
                if (unary.getKind() == Tree.Kind.LOGICAL_COMPLEMENT) {
                    String positive = positiveForm(unary.getExpression());
                    if (positive != null) {
                        reportSingle("negated-helper", unary, "Use " + positive + "(...) instead of negating the helper.");
                    }
                }

                return super.visitUnary(unary, unused);
            }

            private String positiveForm(ExpressionTree expression) {
                while (expression instanceof ParenthesizedTree parenthesized) {
                    expression = parenthesized.getExpression();
                }

                if (!(expression instanceof MethodInvocationTree invocation) || !(invocation.getMethodSelect() instanceof MemberSelectTree select)) {
                    return null;
                }

                String owner = select.getExpression().toString();
                String method = select.getIdentifier().toString();
                if ("StringUtils".equals(owner) && ("isBlank".equals(method) || "isEmpty".equals(method))) {
                    return "StringUtils.isNot" + method.substring(2);
                }

                if ("CollectionUtils".equals(owner) && "isEmpty".equals(method) && !springCollectionUtils) {
                    return "CollectionUtils.isNotEmpty";
                }

                return null;
            }

            @Override
            public Void visitLiteral(LiteralTree literal, Void unused) {
                if (literal.getValue() instanceof String text && text.contains("src/test/resources")) {
                    reportSingle("test-resource-path", literal, RESOURCE_PATH);
                }

                return super.visitLiteral(literal, unused);
            }

            @Override
            public Void visitLambdaExpression(LambdaExpressionTree lambda, Void unused) {
                boolean prev = inLambdaParams;
                inLambdaParams = true;
                try {
                    scan(lambda.getParameters(), unused);
                } finally {
                    inLambdaParams = prev;
                }

                return scan(lambda.getBody(), unused);
            }

            @Override
            public Void visitAnnotation(AnnotationTree annotation, Void unused) {
                String name = annotation.getAnnotationType().toString();
                if ("lombok.SneakyThrows".equals(name) || (importsSneakyThrows && "SneakyThrows".equals(name))) {
                    reportSingle("sneaky-throws", annotation, "Remove @SneakyThrows. Declare the checked exception or handle it explicitly.");
                }

                return super.visitAnnotation(annotation, unused);
            }

            @Override
            public Void visitCatch(CatchTree tree, Void unused) {
                List<? extends StatementTree> statements = tree.getBlock().getStatements();
                if (statements.stream().allMatch(statement -> statement.getKind() == Tree.Kind.EMPTY_STATEMENT)) {
                    long start = positions.getStartPosition(unit, tree.getBlock());
                    long end = positions.getEndPosition(unit, tree.getBlock());
                    if (start >= 0 && end > start) {
                        String body = source.substring((int) start, (int) end);
                        if (body.codePoints().noneMatch(Character::isLetterOrDigit)) {
                            reportSingle("empty-catch", tree, null);
                        }
                    }
                }

                String caught = tree.getParameter().getName().toString();
                if (inTaskStart && statements.size() > 1 && statements.get(statements.size() - 1) instanceof ThrowTree thrown
                    && thrown.getExpression() instanceof IdentifierTree rethrown && rethrown.getName().contentEquals(caught)) {
                    reportSingle("start-cleanup", tree, "Task start() failure ends the task process (TaskCoreApplication exits, Sidecar restarts it). "
                                                        + "Remove the cleanup before rethrowing.");
                }

                caughtNames.push(caught);
                try {
                    return super.visitCatch(tree, unused);
                } finally {
                    caughtNames.pop();
                }
            }

            @Override
            public Void visitVariable(VariableTree variable, Void unused) {
                rejectResolveName("variable", variable.getName(), variable);
                if (variable.getType() != null && Set.of("String", "java.lang.String").contains(variable.getType().toString())) {
                    strings.add(variable.getName().toString());
                }

                if (!inLambdaParams && variable.getType() == null) {
                    long start = positions.getStartPosition(unit, variable);
                    long end = positions.getEndPosition(unit, variable);
                    if (start >= 0 && end > start) {
                        int limit = (int) Math.min(end, start + 64);
                        String head = source.substring((int) start, limit);
                        if (VAR_KEYWORD.matcher(head).find()) {
                            reportSingle("var-local", variable, variable.getName().toString());
                        }
                    }
                }

                if (variable.getType() instanceof ParameterizedTypeTree lhs && variable.getInitializer() instanceof NewClassTree nc && nc.getClassBody() == null
                    && nc.getIdentifier() instanceof ParameterizedTypeTree rhs && !lhs.getTypeArguments().isEmpty() && !rhs.getTypeArguments().isEmpty()
                    && lhs.getTypeArguments().toString().equals(rhs.getTypeArguments().toString())) {
                    reportSingle("diamond", nc, null);
                }

                return super.visitVariable(variable, unused);
            }

            @Override
            public Void visitNewClass(NewClassTree creation, Void unused) {
                checkArguments(creation.getIdentifier(), creation.getArguments());
                return super.visitNewClass(creation, unused);
            }

            @Override
            public Void visitMethodInvocation(MethodInvocationTree invocation, Void unused) {
                checkArguments(invocation.getMethodSelect(), invocation.getArguments());
                checkBooleanFlags(invocation);
                if (!inMainMethod && invocation.getMethodSelect() instanceof MemberSelectTree select) {
                    String methodName = select.getIdentifier().toString();
                    String receiver = select.getExpression().toString();
                    if (("System.out".equals(receiver) || "System.err".equals(receiver)) && PRINT_METHODS.contains(methodName)) {
                        reportSingle("debug-output", invocation, receiver + "." + methodName);
                    } else if ("printStackTrace".equals(methodName) && invocation.getArguments().isEmpty()) {
                        reportSingle("debug-output", invocation, "printStackTrace");
                    }
                }

                if (readsUserDir(invocation)) {
                    reportSingle("test-resource-path", invocation, RESOURCE_PATH);
                }

                if (isLogError(invocation) && dropsThrowable(invocation.getArguments(), caughtNames.peek())) {
                    reportSingle("log-error-throwable", invocation, "Pass the exception as the last argument, log.error(msg, e), so the stack trace is kept.");
                }

                return super.visitMethodInvocation(invocation, unused);
            }

            private void checkBooleanFlags(MethodInvocationTree call) {
                ExpressionTree target = call.getMethodSelect();
                String name;
                if (target instanceof IdentifierTree id) {
                    name = id.getName().toString();
                } else if (target instanceof MemberSelectTree member && member.getExpression() instanceof IdentifierTree id && id.getName().contentEquals("this")) {
                    name = member.getIdentifier().toString();
                } else {
                    return;
                }

                List<? extends ExpressionTree> arguments = call.getArguments();
                MethodTree method = localMethods.get(name);
                if (method == null || method.getParameters().size() != arguments.size()) {
                    return;
                }

                List<String> flags = new ArrayList<>();
                for (int index = 0; index < arguments.size(); index++) {
                    VariableTree parameter = method.getParameters().get(index);
                    if (underlyingValue(arguments.get(index)).getKind() == Tree.Kind.BOOLEAN_LITERAL && "boolean".equals(parameter.getType().toString())) {
                        flags.add(parameter.getName().toString());
                    }
                }

                if (flags.size() > 1) {
                    reportSingle("boolean-flags", call, "Name the boolean arguments for " + String.join(", ", flags) + " before calling " + name + "().");
                }
            }

            private void checkArguments(Tree callee, List<? extends ExpressionTree> arguments) {
                List<ExpressionTree> calculations = new ArrayList<>();
                boolean longCalculation = false;
                for (ExpressionTree argument : arguments) {
                    int cost = ArgumentMath.cost(argument, strings);
                    if (cost >= 3) {
                        calculations.add(argument);
                        longCalculation |= cost >= 4;
                    }
                }

                if (longCalculation || calculations.size() > 1) {
                    long lastLine = -1;
                    for (ExpressionTree argument : calculations) {
                        long start = positions.getStartPosition(unit, argument);
                        if (start >= 0 && line(start) != lastLine) {
                            reportSingle("complex-argument", argument, "Name complex calculations in local variables before passing them as arguments.");
                            lastLine = line(start);
                        }
                    }
                }

                if (arguments.size() >= 3) {
                    checkArgumentLines(callee, arguments);
                }
            }

            private void checkArgumentLines(Tree callee, List<? extends ExpressionTree> arguments) {
                ExpressionTree first = arguments.get(0);
                int opening = (int) positions.getEndPosition(unit, callee);
                int start = (int) positions.getStartPosition(unit, first);
                if (opening < 0 || start <= opening || source.substring(opening, start).strip().equals("( //")) {
                    return;
                }

                int from = 0;
                for (int i = 0; i <= arguments.size(); i++) {
                    if (i == arguments.size() || isMultilineCallback(arguments.get(i))) {
                        if (i - from >= 3) {
                            checkArgumentGroup(arguments.subList(from, i));
                        }

                        from = i + 1;
                    }
                }
            }

            private void checkArgumentGroup(List<? extends ExpressionTree> arguments) {
                boolean inline = false;
                boolean wrapped = false;
                ExpressionTree previous = arguments.get(0);
                for (int i = 1; i < arguments.size(); i++) {
                    ExpressionTree current = arguments.get(i);
                    long end = positions.getEndPosition(unit, previous);
                    long next = positions.getStartPosition(unit, current);
                    if (end <= 0 || next < end) {
                        return;
                    }

                    if (line(end - 1) == line(next)) {
                        inline = true;
                    } else {
                        wrapped = true;
                    }

                    previous = current;
                }

                if (inline && wrapped) {
                    reportSpan("mixed-arguments", arguments.get(0), previous, "Keep arguments together or put one argument per line.");
                }
            }

            private boolean isMultilineCallback(ExpressionTree argument) {
                boolean callback = argument instanceof LambdaExpressionTree || (argument instanceof NewClassTree creation && creation.getClassBody() != null);
                if (!callback) {
                    return false;
                }

                long start = positions.getStartPosition(unit, argument);
                long end = positions.getEndPosition(unit, argument);
                return start >= 0 && end > start && line(start) != line(end - 1);
            }

            private boolean readsUserDir(MethodInvocationTree invocation) {
                if (!(invocation.getMethodSelect() instanceof MemberSelectTree select) || !select.getIdentifier().contentEquals("getProperty")) {
                    return false;
                }

                String receiver = select.getExpression().toString();
                return ("System".equals(receiver) || "java.lang.System".equals(receiver)) && !invocation.getArguments().isEmpty()
                       && invocation.getArguments().get(0) instanceof LiteralTree key && "user.dir".equals(key.getValue());
            }

            private boolean isLogError(MethodInvocationTree invocation) {
                if (!(invocation.getMethodSelect() instanceof MemberSelectTree select) || !select.getIdentifier().contentEquals("error")) {
                    return false;
                }

                ExpressionTree receiver = select.getExpression();
                String name = receiver instanceof MemberSelectTree member ? member.getIdentifier().toString() : receiver.toString();
                return LOGGER_NAME.matcher(name).matches();
            }

            private boolean dropsThrowable(List<? extends ExpressionTree> arguments, String caught) {
                if (arguments.isEmpty()) {
                    return false;
                }

                if (caught != null) {
                    return arguments.stream().noneMatch(argument -> mentions(argument, caught)) || formatsWithoutCause(arguments, caught);
                }

                return currentMethod != null && currentMethod.getParameters().stream()
                    .filter(parameter -> isThrowableType(parameter.getType()))
                    .anyMatch(parameter -> formatsWithoutCause(arguments, parameter.getName().toString()));
            }

            private boolean formatsWithoutCause(List<? extends ExpressionTree> arguments, String name) {
                ExpressionTree last = underlyingValue(arguments.get(arguments.size() - 1));
                if (preservesCause(last, name)) {
                    return false;
                }

                return arguments.stream().anyMatch(argument -> formatsVariable(argument, name) || messageOf(argument, name));
            }

            private boolean isThrowableType(Tree type) {
                String name = type.toString();
                return name.endsWith("Exception") || name.endsWith("Error") || name.endsWith("Throwable");
            }

            private boolean preservesCause(ExpressionTree last, String name) {
                if (last instanceof NewClassTree wrapper && isThrowableType(wrapper.getIdentifier())) {
                    return wrapper.getArguments().stream().anyMatch(argument -> isVariable(argument, name));
                }

                return isVariable(last, name);
            }

            private ExpressionTree underlyingValue(ExpressionTree expression) {
                if (expression instanceof ParenthesizedTree group) {
                    return underlyingValue(group.getExpression());
                }

                if (expression instanceof TypeCastTree cast) {
                    return underlyingValue(cast.getExpression());
                }

                return expression;
            }

            private boolean isVariable(ExpressionTree expression, String name) {
                return underlyingValue(expression) instanceof IdentifierTree id && id.getName().contentEquals(name);
            }

            private boolean formatsVariable(ExpressionTree expression, String name) {
                expression = underlyingValue(expression);
                if (expression instanceof BinaryTree binary && binary.getKind() == Tree.Kind.PLUS) {
                    return formatsVariable(binary.getLeftOperand(), name) || formatsVariable(binary.getRightOperand(), name);
                }

                return isVariable(expression, name);
            }

            private boolean mentions(Tree tree, String name) {
                boolean[] found = { false };
                new TreeScanner<Void, Void>() {

                    @Override
                    public Void visitIdentifier(IdentifierTree identifier, Void ignored) {
                        found[0] |= identifier.getName().contentEquals(name);
                        return null;
                    }
                }.scan(tree, null);
                return found[0];
            }

            private boolean messageOf(Tree tree, String name) {
                boolean[] found = { false };
                new TreeScanner<Void, Void>() {

                    @Override
                    public Void visitMethodInvocation(MethodInvocationTree call, Void ignored) {
                        if (call.getMethodSelect() instanceof MemberSelectTree select && MESSAGE_METHODS.contains(select.getIdentifier().toString())
                            && mentions(select.getExpression(), name)) {
                            found[0] = true;
                        }

                        return super.visitMethodInvocation(call, ignored);
                    }
                }.scan(tree, null);
                return found[0];
            }

            @Override
            public Void visitIf(IfTree tree, Void unused) {
                Tree body = tree.getThenStatement();
                if (body != null && body.getKind() != Tree.Kind.BLOCK) {
                    reportSpan("brace", tree, body, "if");
                }

                Tree elseBody = tree.getElseStatement();
                if (elseBody != null && elseBody.getKind() != Tree.Kind.BLOCK && elseBody.getKind() != Tree.Kind.IF) {
                    reportSingle("brace", elseBody, "else");
                }

                return super.visitIf(tree, unused);
            }

            @Override
            public Void visitForLoop(ForLoopTree tree, Void unused) {
                Tree body = tree.getStatement();
                if (body != null && body.getKind() != Tree.Kind.BLOCK && body.getKind() != Tree.Kind.EMPTY_STATEMENT) {
                    reportSpan("brace", tree, body, "for");
                }

                return super.visitForLoop(tree, unused);
            }

            @Override
            public Void visitEnhancedForLoop(EnhancedForLoopTree tree, Void unused) {
                Tree body = tree.getStatement();
                if (body != null && body.getKind() != Tree.Kind.BLOCK && body.getKind() != Tree.Kind.EMPTY_STATEMENT) {
                    reportSpan("brace", tree, body, "for");
                }

                return super.visitEnhancedForLoop(tree, unused);
            }

            @Override
            public Void visitWhileLoop(WhileLoopTree tree, Void unused) {
                Tree body = tree.getStatement();
                if (body != null && body.getKind() != Tree.Kind.BLOCK && body.getKind() != Tree.Kind.EMPTY_STATEMENT) {
                    reportSpan("brace", tree, body, "while");
                }

                return super.visitWhileLoop(tree, unused);
            }

            @Override
            public Void visitDoWhileLoop(DoWhileLoopTree tree, Void unused) {
                Tree body = tree.getStatement();
                if (body != null && body.getKind() != Tree.Kind.BLOCK && body.getKind() != Tree.Kind.EMPTY_STATEMENT) {
                    reportSpan("brace", tree, body, "do");
                }

                return super.visitDoWhileLoop(tree, unused);
            }

            @Override
            public Void visitBlock(BlockTree block, Void unused) {
                reportStatements(block.getStatements());
                return super.visitBlock(block, unused);
            }

            @Override
            public Void visitCase(CaseTree branch, Void unused) {
                if (branch.getStatements() != null) {
                    reportStatements(branch.getStatements());
                }

                return super.visitCase(branch, unused);
            }

            private void reportStatements(List<? extends StatementTree> statements) {
                StatementTree previous = null;
                for (StatementTree statement : statements) {
                    if (isIfBlock(previous) && isIfBlock(statement)) {
                        reportPair("if-gap", previous, statement, null);
                    } else if (isEarlyReturnGuard(previous) && statement.getKind() != Tree.Kind.BREAK) {
                        reportPair("return-gap", previous, statement, null);
                    } else if (isEarlyExitGuard(previous) && statement.getKind() != Tree.Kind.BREAK) {
                        reportPair("guard-gap", previous, statement, null);
                    } else if (isIfBlock(previous) && isLoop(statement)) {
                        reportPair("if-loop-gap", previous, statement, null);
                    } else if (isIfElseBlock(previous) && !isExitOrBreak(statement)) {
                        reportPair("if-else-gap", previous, statement, null);
                    } else if (isLoop(previous) && (isIfBlock(statement) || isLoop(statement))) {
                        reportPair("loop-block-gap", previous, statement, null);
                    } else if (previous != null && previous.getKind() == Tree.Kind.TRY && !isExitOrBreak(statement)) {
                        reportPair("try-gap", previous, statement, null);
                    } else if (isLoop(statement) && previous instanceof ExpressionStatementTree expression && expression.getExpression() instanceof MethodInvocationTree
                               && line(positions.getStartPosition(unit, previous)) < line(positions.getEndPosition(unit, previous) - 1)) {
                        reportPair("loop-gap", previous, statement, null);
                    }

                    previous = statement;
                }
            }

            @Override
            public Void visitClass(ClassTree tree, Void unused) {
                rejectResolveName("class", tree.getSimpleName(), tree);
                boolean topLevel = unit.getTypeDecls().contains(tree);
                if (topLevel && tree.getKind() == Tree.Kind.CLASS && tree.getModifiers().getFlags().contains(Modifier.FINAL)) {
                    reportFinalKeyword(tree);
                }

                if (topLevel && !tree.getModifiers().getFlags().contains(Modifier.PUBLIC)) {
                    reportDeclarationLine(tree, "public-class", "Make this top-level class public and keep it in its own file.");
                }

                Tree previous = null;
                for (Tree member : tree.getMembers()) {
                    if (isRegularField(tree, previous, unit, positions) && isRegularField(tree, member, unit, positions)) {
                        String leftName = ((VariableTree) previous).getName().toString();
                        String rightName = ((VariableTree) member).getName().toString();
                        String rule = (explicitStaticFinal(previous, unit, positions, source) && explicitStaticFinal(member, unit, positions, source)) ? "static-field" : "field";
                        reportPair(rule, previous, member, leftName + ":" + rightName);
                    }

                    previous = member;
                }

                Map<String, MethodTree> enclosing = localMethods;
                localMethods = new HashMap<>();
                for (Tree member : tree.getMembers()) {
                    if (member instanceof MethodTree method && method.getReturnType() != null) {
                        String name = method.getName().toString();
                        localMethods.put(name, localMethods.containsKey(name) ? null : method);
                    }
                }

                try {
                    reportAlwaysInverted(unit, positions, sourceFile, tree, localMethods);
                    return super.visitClass(tree, unused);
                } finally {
                    localMethods = enclosing;
                }
            }

            private boolean isIfBlock(Tree tree) {
                return tree instanceof IfTree branch && branch.getThenStatement().getKind() == Tree.Kind.BLOCK;
            }

            private boolean isIfElseBlock(Tree tree) {
                return tree instanceof IfTree branch && branch.getElseStatement() != null && branch.getThenStatement().getKind() == Tree.Kind.BLOCK;
            }

            private boolean isEarlyReturnGuard(Tree tree) {
                if (!(tree instanceof IfTree branch) || branch.getElseStatement() != null || !(branch.getThenStatement() instanceof BlockTree block)) {
                    return false;
                }

                List<? extends StatementTree> statements = block.getStatements();
                return !statements.isEmpty() && statements.get(statements.size() - 1).getKind() == Tree.Kind.RETURN;
            }

            private boolean isEarlyExitGuard(Tree tree) {
                if (!(tree instanceof IfTree branch) || branch.getElseStatement() != null || !(branch.getThenStatement() instanceof BlockTree block)) {
                    return false;
                }

                List<? extends StatementTree> statements = block.getStatements();
                if (statements.isEmpty()) {
                    return false;
                }

                Tree.Kind last = statements.get(statements.size() - 1).getKind();
                return last == Tree.Kind.THROW || last == Tree.Kind.CONTINUE || last == Tree.Kind.BREAK || last == Tree.Kind.YIELD;
            }

            private boolean isLoop(Tree tree) {
                if (tree == null) {
                    return false;
                }

                Tree.Kind kind = tree.getKind();
                return kind == Tree.Kind.FOR_LOOP || kind == Tree.Kind.ENHANCED_FOR_LOOP || kind == Tree.Kind.WHILE_LOOP || kind == Tree.Kind.DO_WHILE_LOOP;
            }

            private boolean isExitOrBreak(Tree tree) {
                Tree.Kind kind = tree.getKind();
                return kind == Tree.Kind.RETURN || kind == Tree.Kind.THROW || kind == Tree.Kind.BREAK || kind == Tree.Kind.YIELD;
            }

            private long line(long position) {
                return unit.getLineMap().getLineNumber(position);
            }

            private void rejectResolveName(String kind, CharSequence name, Tree tree) {
                if (!startsWithResolve(name)) {
                    return;
                }

                String suggestion = resolveNameReplacement(kind, name.toString());
                String detail = "Do not start this " + kind + " name '" + name + "' with \"resolve\". ";
                detail += suggestion == null ? "Name what it is, not the lookup." : "Name the result, for example " + suggestion + ".";
                reportSingle("resolve-name", tree, detail);
            }

            private void reportSingle(String rule, Tree tree, String detail) {
                reportSpan(rule, tree, tree, detail);
            }

            private void reportFinalKeyword(ClassTree tree) {
                long start = positions.getStartPosition(unit, tree.getModifiers());
                long end = positions.getEndPosition(unit, tree.getModifiers());
                Matcher keyword = start >= 0 && end > start ? FINAL_MODIFIER.matcher(source.substring((int) start, (int) end)) : null;
                if (keyword != null && keyword.find()) {
                    long line = line(start + keyword.start());
                    System.out.println(sourceFile + ":final-class:" + line + ":" + line + ":Remove final from this top-level class. New classes stay non-final.");
                }
            }

            private void reportDeclarationLine(ClassTree tree, String rule, String message) {
                long start = Math.max(positions.getStartPosition(unit, tree), positions.getEndPosition(unit, tree.getModifiers()));
                Matcher declaration = Pattern.compile("(?:\\b(?:class|interface|enum|record)|@interface)\\s+" +Pattern.quote(tree.getSimpleName().toString()) + "\\b")
                    .matcher(source);
                if (start >= 0 && declaration.find((int) start)) {
                    long line = line(declaration.start());
                    System.out.println(sourceFile + ":" + rule + ":" + line + ":" + line + ":" + message);
                }
            }

            private void reportSpan(String rule, Tree startTree, Tree endTree, String detail) {
                long start = positions.getStartPosition(unit, startTree);
                long end = positions.getEndPosition(unit, endTree);
                if (start >= 0 && end > start) {
                    String suffix = detail == null ? "" : ":" + detail;
                    System.out.println(sourceFile + ":" + rule + ":" + line(start) + ":" + line(end - 1) + suffix);
                }
            }

            private void reportPair(String rule, Tree previous, Tree current, String detail) {
                long leftStart = positions.getStartPosition(unit, previous);
                long leftEnd = positions.getEndPosition(unit, previous);
                long rightStart = positions.getStartPosition(unit, current);
                long rightEnd = positions.getEndPosition(unit, current);
                if (leftStart >= 0 && leftStart < rightStart && leftEnd > leftStart && rightEnd > rightStart) {
                    String suffix = detail == null ? "" : ":" + detail;
                    System.out.println(sourceFile + ":" + rule + ":" + line(leftStart) + ":" + line(leftEnd - 1) + ":" + line(rightStart) + ":" + line(rightEnd - 1) + suffix);
                }
            }
        }.scan(unit, null);
    }

    private static boolean startsWithResolve(CharSequence name) {
        String text = name == null ? "" : name.toString();
        return text.regionMatches(true, 0, "resolve", 0, "resolve".length());
    }

    private static String resolveNameReplacement(String kind, String name) {
        int index = "resolve".length();
        if (index < name.length() && name.charAt(index) == '_') {
            index++;
        }

        if (index >= name.length() || !Character.isLetter(name.charAt(index))) {
            return null;
        }

        boolean word = Character.isUpperCase(name.charAt(index)) || index > "resolve".length();
        if (!word) {
            return null;
        }

        String rest = name.substring(index);
        boolean acronym = rest.length() > 1 && rest.chars().skip(1).allMatch(Character::isUpperCase);
        if ("class".equals(kind)) {
            return acronym ? rest.toUpperCase(Locale.ROOT) : Character.toUpperCase(rest.charAt(0)) + rest.substring(1);
        }

        return acronym ? rest.toLowerCase(Locale.ROOT) : Character.toLowerCase(rest.charAt(0)) + rest.substring(1);
    }

    private static boolean isOverride(MethodTree method) {
        for (AnnotationTree annotation : method.getModifiers().getAnnotations()) {
            String name = annotation.getAnnotationType().toString();
            if ("Override".equals(name) || "java.lang.Override".equals(name)) {
                return true;
            }
        }

        return false;
    }

    /** IDEA: every call of this private boolean method is written as !method(). */
    private static void reportAlwaysInverted(CompilationUnitTree unit, SourcePositions positions, String sourceFile, ClassTree owner,
                                             Map<String, MethodTree> localMethods) {
        Map<String, MethodTree> methods = new HashMap<>();
        for (MethodTree method : localMethods.values()) {
            if (method != null && method.getModifiers().getFlags().contains(Modifier.PRIVATE) && "boolean".equals(method.getReturnType().toString())) {
                methods.put(method.getName() + "#" + method.getParameters().size(), method);
            }
        }

        if (methods.isEmpty()) {
            return;
        }

        Set<MethodInvocationTree> inverted = Collections.newSetFromMap(new IdentityHashMap<>());
        Map<String, List<MethodInvocationTree>> calls = new HashMap<>();
        Set<String> referenced = new HashSet<>();
        Set<String> blocked = new HashSet<>();
        new TreeScanner<Void, Void>() {

            private boolean nested;

            @Override
            public Void visitClass(ClassTree tree, Void unused) {
                boolean previous = nested;
                nested = true;
                try {
                    return super.visitClass(tree, unused);
                } finally {
                    nested = previous;
                }
            }

            @Override
            public Void visitUnary(UnaryTree unary, Void unused) {
                if (unary.getKind() == Tree.Kind.LOGICAL_COMPLEMENT) {
                    ExpressionTree expression = unary.getExpression();
                    while (expression instanceof ParenthesizedTree parenthesized) {
                        expression = parenthesized.getExpression();
                    }

                    if (expression instanceof UnaryTree nested && nested.getKind() == Tree.Kind.LOGICAL_COMPLEMENT) {
                        return scan(nested.getExpression(), unused);
                    }

                    if (expression instanceof MethodInvocationTree invocation) {
                        inverted.add(invocation);
                    }
                }

                return super.visitUnary(unary, unused);
            }

            @Override
            public Void visitMethodInvocation(MethodInvocationTree invocation, Void unused) {
                String key = callKey(invocation);
                if (!nested && key != null && methods.containsKey(key)) {
                    calls.computeIfAbsent(key, ignored -> new ArrayList<>()).add(invocation);
                } else {
                    String foreign = anyKey(invocation);
                    if (foreign != null && methods.containsKey(foreign)) {
                        blocked.add(foreign);
                    }
                }

                return super.visitMethodInvocation(invocation, unused);
            }

            @Override
            public Void visitMemberReference(MemberReferenceTree reference, Void unused) {
                String name = reference.getName().toString();
                for (String candidate : methods.keySet()) {
                    if (candidate.startsWith(name + "#")) {
                        referenced.add(candidate);
                    }
                }

                return super.visitMemberReference(reference, unused);
            }

            private String callKey(MethodInvocationTree invocation) {
                ExpressionTree select = invocation.getMethodSelect();
                String name;
                if (select instanceof IdentifierTree identifier) {
                    name = identifier.getName().toString();
                } else if (select instanceof MemberSelectTree member) {
                    String qualifier = member.getExpression().toString();
                    if (!"this".equals(qualifier) && !owner.getSimpleName().contentEquals(qualifier)) {
                        return null;
                    }

                    name = member.getIdentifier().toString();
                } else {
                    return null;
                }

                return name + "#" + invocation.getArguments().size();
            }

            private String anyKey(MethodInvocationTree invocation) {
                ExpressionTree select = invocation.getMethodSelect();
                String name;
                if (select instanceof IdentifierTree identifier) {
                    name = identifier.getName().toString();
                } else if (select instanceof MemberSelectTree member) {
                    name = member.getIdentifier().toString();
                } else {
                    return null;
                }

                return name + "#" + invocation.getArguments().size();
            }
        }.scan(owner.getMembers(), null);

        for (Map.Entry<String, MethodTree> entry : methods.entrySet()) {
            if (referenced.contains(entry.getKey()) || blocked.contains(entry.getKey())) {
                continue;
            }

            List<MethodInvocationTree> sites = calls.get(entry.getKey());
            if (sites == null || sites.isEmpty() || !inverted.containsAll(sites)) {
                continue;
            }

            String message = "Calls to boolean method '" + entry.getValue().getName() + "()' are always inverted";
            reportTree(unit, positions, sourceFile, "inverted-boolean", entry.getValue(), message);
            for (MethodInvocationTree site : sites) {
                reportTree(unit, positions, sourceFile, "inverted-boolean", site, message);
            }
        }
    }

    private static void reportTree(CompilationUnitTree unit, SourcePositions positions, String sourceFile, String rule, Tree tree, String detail) {
        long start = positions.getStartPosition(unit, tree);
        long end = positions.getEndPosition(unit, tree);
        if (start >= 0 && end > start) {
            long first = unit.getLineMap().getLineNumber(start);
            long last = unit.getLineMap().getLineNumber(end - 1);
            System.out.println(sourceFile + ":" + rule + ":" + first + ":" + last + ":" + detail);
        }
    }
}
