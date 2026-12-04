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

import com.sun.source.tree.BlockTree;
import com.sun.source.tree.CaseTree;
import com.sun.source.tree.ClassTree;
import com.sun.source.tree.CompilationUnitTree;
import com.sun.source.tree.ExpressionStatementTree;
import com.sun.source.tree.IfTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.StatementTree;
import com.sun.source.tree.Tree;
import com.sun.source.tree.VariableTree;
import com.sun.source.util.JavacTask;
import com.sun.source.util.SourcePositions;
import com.sun.source.util.TreeScanner;
import com.sun.source.util.Trees;

class CheckJavaLayout {

    private static final Pattern STATIC_MODIFIER = Pattern.compile("\\bstatic\\b");

    private static final Pattern FINAL_MODIFIER = Pattern.compile("\\bfinal\\b");

    public static void main(String[] args) throws IOException {
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        DiagnosticCollector<JavaFileObject> diagnostics = new DiagnosticCollector<>();
        try (StandardJavaFileManager files = compiler.getStandardFileManager(diagnostics, null, StandardCharsets.UTF_8)) {
            JavacTask parser = (JavacTask) compiler.getTask(null, files, diagnostics, List.of("-proc:none"), null,
                    files.getJavaFileObjectsFromStrings(Arrays.asList(args)));
            SourcePositions positions = Trees.instance(parser).getSourcePositions();
            for (CompilationUnitTree unit : parser.parse()) {
                reportLayout(unit, positions);
            }
            boolean parseFailed = false;
            for (Diagnostic<? extends JavaFileObject> diagnostic : diagnostics.getDiagnostics()) {
                if (diagnostic.getKind() == Diagnostic.Kind.ERROR) {
                    JavaFileObject source = diagnostic.getSource();
                    String name = source == null ? "Java source" : source.getName();
                    System.err.println(name + ":" + diagnostic.getLineNumber() + ": "
                            + diagnostic.getMessage(Locale.ROOT));
                    parseFailed = true;
                }
            }
            if (parseFailed) {
                System.exit(2);
            }
        }
    }

    private static boolean explicitStaticFinal(Tree tree, CompilationUnitTree unit, SourcePositions positions, String source) {
        if (!(tree instanceof VariableTree field) || field.getType() == null
                || !field.getModifiers().getFlags().containsAll(Set.of(Modifier.STATIC, Modifier.FINAL))) {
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

    private static void reportLayout(CompilationUnitTree unit, SourcePositions positions) throws IOException {
        String sourceFile = Path.of(unit.getSourceFile().toUri()).getFileName().toString();
        String source = unit.getSourceFile().getCharContent(true).toString();
        new TreeScanner<Void, Void>() {
            @Override
            public Void visitIf(IfTree tree, Void unused) {
                Tree body = tree.getThenStatement();
                if (body != null && body.getKind() != Tree.Kind.BLOCK) {
                    long start = positions.getStartPosition(unit, tree);
                    long end = positions.getEndPosition(unit, body);
                    if (start >= 0 && end > start) {
                        long first = unit.getLineMap().getLineNumber(start);
                        long last = unit.getLineMap().getLineNumber(end - 1);
                        System.out.println(sourceFile + ":if:" + first + ":" + last);
                    }
                }
                return super.visitIf(tree, unused);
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
                        reportPair("if-gap", previous, statement);
                    } else if (isEarlyReturn(previous)) {
                        reportPair("return-gap", previous, statement);
                    } else if ((statement.getKind() == Tree.Kind.FOR_LOOP
                            || statement.getKind() == Tree.Kind.ENHANCED_FOR_LOOP)
                            && previous instanceof ExpressionStatementTree expression
                            && expression.getExpression() instanceof MethodInvocationTree
                            && line(positions.getStartPosition(unit, previous))
                                < line(positions.getEndPosition(unit, previous) - 1)) {
                        reportPair("loop-gap", previous, statement);
                    }
                    previous = statement;
                }
            }

            @Override
            public Void visitClass(ClassTree tree, Void unused) {
                Tree previous = null;
                for (Tree member : tree.getMembers()) {
                    if (explicitStaticFinal(previous, unit, positions, source)
                            && explicitStaticFinal(member, unit, positions, source)) {
                        reportPair("field", previous, member);
                    }
                    previous = member;
                }
                return super.visitClass(tree, unused);
            }

            private boolean isIfBlock(Tree tree) {
                return tree instanceof IfTree branch && branch.getThenStatement().getKind() == Tree.Kind.BLOCK;
            }

            private boolean isEarlyReturn(Tree tree) {
                if (!(tree instanceof IfTree branch) || branch.getElseStatement() != null
                        || !(branch.getThenStatement() instanceof BlockTree block)) {
                    return false;
                }
                List<? extends StatementTree> statements = block.getStatements();
                return !statements.isEmpty() && statements.get(statements.size() - 1).getKind() == Tree.Kind.RETURN;
            }

            private long line(long position) {
                return unit.getLineMap().getLineNumber(position);
            }

            private void reportPair(String rule, Tree previous, Tree current) {
                long leftStart = positions.getStartPosition(unit, previous);
                long leftEnd = positions.getEndPosition(unit, previous);
                long rightStart = positions.getStartPosition(unit, current);
                long rightEnd = positions.getEndPosition(unit, current);
                if (leftStart >= 0 && leftStart < rightStart && leftEnd > leftStart && rightEnd > rightStart) {
                    System.out.println(sourceFile + ":" + rule + ":" + line(leftStart) + ":" + line(leftEnd - 1)
                            + ":" + line(rightStart) + ":" + line(rightEnd - 1));
                }
            }
        }.scan(unit, null);
    }
}
