import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;

import javax.lang.model.element.Modifier;
import javax.tools.Diagnostic;
import javax.tools.DiagnosticCollector;
import javax.tools.JavaCompiler;
import javax.tools.JavaFileObject;
import javax.tools.StandardJavaFileManager;
import javax.tools.ToolProvider;

import com.sun.source.tree.AnnotationTree;
import com.sun.source.tree.BlockTree;
import com.sun.source.tree.CaseTree;
import com.sun.source.tree.CatchTree;
import com.sun.source.tree.ClassTree;
import com.sun.source.tree.CompilationUnitTree;
import com.sun.source.tree.DoWhileLoopTree;
import com.sun.source.tree.EnhancedForLoopTree;
import com.sun.source.tree.ExpressionStatementTree;
import com.sun.source.tree.ForLoopTree;
import com.sun.source.tree.IfTree;
import com.sun.source.tree.ImportTree;
import com.sun.source.tree.LambdaExpressionTree;
import com.sun.source.tree.MemberSelectTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.MethodTree;
import com.sun.source.tree.NewClassTree;
import com.sun.source.tree.ParameterizedTypeTree;
import com.sun.source.tree.StatementTree;
import com.sun.source.tree.Tree;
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

        boolean importsSneakyThrows = unit.getImports() //
            .stream()
            .anyMatch(tree -> tree.getQualifiedIdentifier().toString().equals("lombok.SneakyThrows") || tree.getQualifiedIdentifier().toString().equals("lombok.*"));

        new TreeScanner<Void, Void>() {

            private boolean inMainMethod   = false;

            private boolean inLambdaParams = false;

            @Override
            public Void visitMethod(MethodTree method, Void unused) {
                boolean prev = inMainMethod;
                inMainMethod = isMainMethod(method);
                try {
                    return super.visitMethod(method, unused);
                } finally {
                    inMainMethod = prev;
                }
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
                    reportSingle("sneaky-throws", annotation, null);
                }

                return super.visitAnnotation(annotation, unused);
            }

            @Override
            public Void visitCatch(CatchTree tree, Void unused) {
                if (tree.getBlock() != null && tree.getBlock().getStatements().isEmpty()) {
                    long start = positions.getStartPosition(unit, tree.getBlock());
                    long end = positions.getEndPosition(unit, tree.getBlock());
                    if (start >= 0 && end > start) {
                        String body = source.substring((int) start, (int) end);
                        if (!body.contains("//") && !body.contains("/*")) {
                            reportSingle("empty-catch", tree, null);
                        }
                    }
                }

                return super.visitCatch(tree, unused);
            }

            @Override
            public Void visitVariable(VariableTree variable, Void unused) {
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
            public Void visitMethodInvocation(MethodInvocationTree invocation, Void unused) {
                if (!inMainMethod && invocation.getMethodSelect() instanceof MemberSelectTree select) {
                    String methodName = select.getIdentifier().toString();
                    String receiver = select.getExpression().toString();
                    if (("System.out".equals(receiver) || "System.err".equals(receiver)) && PRINT_METHODS.contains(methodName)) {
                        reportSingle("debug-output", invocation, receiver + "." + methodName);
                    } else if ("printStackTrace".equals(methodName) && invocation.getArguments().isEmpty()) {
                        reportSingle("debug-output", invocation, "printStackTrace");
                    }
                }

                return super.visitMethodInvocation(invocation, unused);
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

                return super.visitClass(tree, unused);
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

            private void reportSingle(String rule, Tree tree, String detail) {
                reportSpan(rule, tree, tree, detail);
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
}
