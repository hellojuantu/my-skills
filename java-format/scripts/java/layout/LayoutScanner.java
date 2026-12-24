import java.util.ArrayDeque;
import java.util.Deque;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

import com.sun.source.tree.AnnotationTree;
import com.sun.source.tree.AssignmentTree;
import com.sun.source.tree.BinaryTree;
import com.sun.source.tree.BlockTree;
import com.sun.source.tree.CaseTree;
import com.sun.source.tree.CatchTree;
import com.sun.source.tree.ClassTree;
import com.sun.source.tree.ConditionalExpressionTree;
import com.sun.source.tree.DoWhileLoopTree;
import com.sun.source.tree.EnhancedForLoopTree;
import com.sun.source.tree.ForLoopTree;
import com.sun.source.tree.IdentifierTree;
import com.sun.source.tree.IfTree;
import com.sun.source.tree.LambdaExpressionTree;
import com.sun.source.tree.LiteralTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.MethodTree;
import com.sun.source.tree.NewClassTree;
import com.sun.source.tree.ParameterizedTypeTree;
import com.sun.source.tree.StatementTree;
import com.sun.source.tree.ThrowTree;
import com.sun.source.tree.Tree;
import com.sun.source.tree.UnaryTree;
import com.sun.source.tree.VariableTree;
import com.sun.source.tree.WhileLoopTree;
import com.sun.source.util.TreeScanner;

public class LayoutScanner extends TreeScanner<Void, Void> {

    private static final Pattern    VAR_KEYWORD   = Pattern.compile("\\bvar\\b");

    private static final Pattern    TABLE_DDL     = Pattern.compile("(?is)^\\s*(?:<script>\\s*)?(?:create|drop|alter|truncate)\\s+table\\s+");

    private static final Pattern    JAVA_SQL      = Pattern.compile(
        "(?is)^\\s*(?:<script>\\s*)?(?:select\\s+(?:(?:distinct\\s+)?[\\w.$\\x60*]+\\s*(?:[,(]|from\\b)|\\d+\\s*$|\\*)"
        + "|(?:insert|replace)\\s+(?:ignore\\s+)?into\\s+[\\w\\x60]|delete\\s+from\\s+[\\w\\x60]|update\\s+[\\w.\\x60]+\\s+set\\s+)");

    private final LayoutContext      ctx;

    private final LogAndMessageRules messages      = new LogAndMessageRules();

    private final Deque<String>      caughtNames   = new ArrayDeque<>();

    private final Deque<ClassTree>  owners        = new ArrayDeque<>();

    private Map<String, MethodTree> localMethods  = Map.of();

    private Set<String>             strings       = new HashSet<>();

    private Set<String>             jsonNodes     = new HashSet<>();

    private boolean                 inCondition;

    private MethodTree              currentMethod;

    private boolean                 inMainMethod;

    private boolean                 inTaskStart;

    private boolean                 inLambdaParams;

    public LayoutScanner(LayoutContext ctx) {
        this.ctx = ctx;
    }

    @Override
    public Void visitClass(ClassTree tree, Void unused) {
        ctx.rejectResolveName("class", tree.getSimpleName(), tree);
        DesignAndBoundaryRules.checkClassModifiers(ctx, tree);
        DesignAndBoundaryRules.checkUnusedFields(ctx, tree);
        SpacingAndBraceRules.checkFieldSpacing(ctx, tree);
        DesignAndBoundaryRules.checkConstructor(ctx, tree);
        Set<String> enclosingNodes = jsonNodes;
        jsonNodes = new HashSet<>();
        Map<String, MethodTree> enclosing = localMethods;
        localMethods = new HashMap<>();
        for (Tree member : tree.getMembers()) {
            if (member instanceof VariableTree field) {
                DesignAndBoundaryRules.checkField(ctx, tree, field);
            }

            if (member instanceof ClassTree nested) {
                DesignAndBoundaryRules.checkNestedModel(ctx, tree, nested);
            }

            if (member instanceof MethodTree method && method.getReturnType() != null) {
                DesignAndBoundaryRules.checkMapperParameters(ctx, tree, method);
                String name = method.getName().toString();
                localMethods.put(name, localMethods.containsKey(name) ? null : method);
            }
        }

        owners.push(tree);
        messages.enterScope();
        try {
            InvertedBooleanRules.check(ctx, tree, localMethods);
            return super.visitClass(tree, unused);
        } finally {
            messages.exitScope();
            owners.pop();
            localMethods = enclosing;
            jsonNodes = enclosingNodes;
        }
    }

    @Override
    public Void visitMethod(MethodTree method, Void unused) {
        if (!LayoutContext.isOverride(method)) {
            ctx.rejectResolveName("method", method.getName(), method);
        }

        boolean endpoint = DesignAndBoundaryRules.checkEndpoint(ctx, method);
        DesignAndBoundaryRules.checkMethodDesign(ctx, owners.peek(), method, endpoint);
        Set<String> enclosingNodes = jsonNodes;
        jsonNodes = new HashSet<>(jsonNodes);
        boolean prevMain = inMainMethod;
        boolean prevStart = inTaskStart;
        MethodTree previousMethod = currentMethod;
        Set<String> enclosingStrings = strings;
        strings = new HashSet<>();
        currentMethod = method;
        inMainMethod = CallAndExpressionRules.isMainMethod(method);
        inTaskStart = ctx.isCloudCanalWorker() && "start".contentEquals(method.getName()) && method.getParameters().isEmpty();
        messages.enterScope();
        try {
            return super.visitMethod(method, unused);
        } finally {
            messages.exitScope();
            jsonNodes = enclosingNodes;
            strings = enclosingStrings;
            currentMethod = previousMethod;
            inMainMethod = prevMain;
            inTaskStart = prevStart;
        }
    }

    @Override
    public Void visitConditionalExpression(ConditionalExpressionTree choice, Void unused) {
        CallAndExpressionRules.checkTernary(ctx, choice);
        return super.visitConditionalExpression(choice, unused);
    }

    @Override
    public Void visitUnary(UnaryTree unary, Void unused) {
        CallAndExpressionRules.checkNegatedHelper(ctx, unary);
        return super.visitUnary(unary, unused);
    }

    @Override
    public Void visitBinary(BinaryTree binary, Void unused) {
        boolean logical = binary.getKind() == Tree.Kind.CONDITIONAL_AND || binary.getKind() == Tree.Kind.CONDITIONAL_OR;
        CallAndExpressionRules.checkLogicalCondition(ctx, binary, inCondition);
        boolean outer = inCondition;
        inCondition = logical;
        try {
            return super.visitBinary(binary, unused);
        } finally {
            inCondition = outer;
        }
    }

    private boolean isMapperSql(String sql) {
        if (JAVA_SQL.matcher(sql).find()) {
            return true;
        }

        if (!TABLE_DDL.matcher(sql).find()) {
            return false;
        }

        // Flyway owns schema changes. Keep checking DML and queries even in migrations.
        ClassTree owner = owners.peek();
        return owner == null || !ctx.isFlywayMigration(owner);
    }

    @Override
    public Void visitLiteral(LiteralTree literal, Void unused) {
        if (literal.getKind() == Tree.Kind.LONG_LITERAL) {
            long end = ctx.end(literal);
            if (end > 0 && ctx.getSource().charAt((int) end - 1) == 'l') {
                ctx.reportSingle("long-suffix", literal, "Use uppercase L for long literals.");
            }
        }

        if (ctx.isBusinessSql() && literal.getValue() instanceof String sql && isMapperSql(sql)) {
            ctx.reportSingle("java-sql", literal, "Move this SQL statement to a MyBatis mapper XML file.");
        }

        if (literal.getValue() instanceof String text && text.contains("src/test/resources")) {
            ctx.reportSingle("test-resource-path", literal, CallAndExpressionRules.RESOURCE_PATH);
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
        if ("lombok.SneakyThrows".equals(name) || (ctx.isImportsSneakyThrows() && "SneakyThrows".equals(name))) {
            ctx.reportSingle("sneaky-throws", annotation, "Remove @SneakyThrows. Declare the checked exception or handle it explicitly.");
        }

        return super.visitAnnotation(annotation, unused);
    }

    @Override
    public Void visitCatch(CatchTree tree, Void unused) {
        List<? extends StatementTree> statements = tree.getBlock().getStatements();
        if (statements.stream().allMatch(statement -> statement.getKind() == Tree.Kind.EMPTY_STATEMENT)) {
            long start = ctx.start(tree.getBlock());
            long end = ctx.end(tree.getBlock());
            if (start >= 0 && end > start) {
                String body = ctx.getSource().substring((int) start, (int) end);
                if (body.codePoints().noneMatch(Character::isLetterOrDigit)) {
                    ctx.reportSingle("empty-catch", tree, null);
                }
            }
        }

        String caught = tree.getParameter().getName().toString();
        if (inTaskStart && statements.size() > 1 && statements.get(statements.size() - 1) instanceof ThrowTree thrown
            && thrown.getExpression() instanceof IdentifierTree rethrown && rethrown.getName().contentEquals(caught)) {
            String message = "Task start() failure ends the task process (TaskCoreApplication exits, Sidecar restarts it). Remove the cleanup before rethrowing.";
            ctx.reportSingle("start-cleanup", tree, message);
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
        ctx.rejectResolveName("variable", variable.getName(), variable);
        messages.registerVariable(ctx, variable);
        if (variable.getType() != null && Set.of("String", "java.lang.String").contains(variable.getType().toString())) {
            strings.add(variable.getName().toString());
        }

        if (DesignAndBoundaryRules.jsonType(variable.getType())) {
            jsonNodes.add(variable.getName().toString());
        }

        if (!inLambdaParams && variable.getType() == null) {
            long start = ctx.start(variable);
            long end = ctx.end(variable);
            if (start >= 0 && end > start) {
                int limit = (int) Math.min(end, start + 64);
                String head = ctx.getSource().substring((int) start, limit);
                if (VAR_KEYWORD.matcher(head).find()) {
                    ctx.reportSingle("var-local", variable, variable.getName().toString());
                }
            }
        }

        if (variable.getType() instanceof ParameterizedTypeTree lhs && variable.getInitializer() instanceof NewClassTree nc && nc.getClassBody() == null
            && nc.getIdentifier() instanceof ParameterizedTypeTree rhs && !lhs.getTypeArguments().isEmpty() && !rhs.getTypeArguments().isEmpty()
            && lhs.getTypeArguments().toString().equals(rhs.getTypeArguments().toString())) {
            ctx.reportSingle("diamond", nc, null);
        }

        return super.visitVariable(variable, unused);
    }

    @Override
    public Void visitNewClass(NewClassTree creation, Void unused) {
        CallAndExpressionRules.checkArguments(ctx, creation.getIdentifier(), creation.getArguments(), strings);
        return super.visitNewClass(creation, unused);
    }

    @Override
    public Void visitAssignment(AssignmentTree assignment, Void unused) {
        messages.registerAssignment(assignment);
        return super.visitAssignment(assignment, unused);
    }

    @Override
    public Void visitThrow(ThrowTree thrown, Void unused) {
        messages.checkThrow(ctx, thrown);
        return super.visitThrow(thrown, unused);
    }

    @Override
    public Void visitMethodInvocation(MethodInvocationTree invocation, Void unused) {
        CallAndExpressionRules.checkArguments(ctx, invocation.getMethodSelect(), invocation.getArguments(), strings);
        CallAndExpressionRules.checkLiteralKey(ctx, invocation, jsonNodes);
        CallAndExpressionRules.checkBooleanFlags(ctx, invocation, localMethods);
        CallAndExpressionRules.checkInvocationGuards(ctx, invocation, inMainMethod, caughtNames.peek(), currentMethod);
        messages.checkInvocation(ctx, invocation);
        return super.visitMethodInvocation(invocation, unused);
    }

    @Override
    public Void visitIf(IfTree tree, Void unused) {
        SpacingAndBraceRules.checkIfBraces(ctx, tree);
        return super.visitIf(tree, unused);
    }

    @Override
    public Void visitForLoop(ForLoopTree tree, Void unused) {
        SpacingAndBraceRules.checkLoopBraces(ctx, tree, tree.getStatement(), "for");
        return super.visitForLoop(tree, unused);
    }

    @Override
    public Void visitEnhancedForLoop(EnhancedForLoopTree tree, Void unused) {
        SpacingAndBraceRules.checkLoopBraces(ctx, tree, tree.getStatement(), "for");
        return super.visitEnhancedForLoop(tree, unused);
    }

    @Override
    public Void visitWhileLoop(WhileLoopTree tree, Void unused) {
        SpacingAndBraceRules.checkLoopBraces(ctx, tree, tree.getStatement(), "while");
        return super.visitWhileLoop(tree, unused);
    }

    @Override
    public Void visitDoWhileLoop(DoWhileLoopTree tree, Void unused) {
        SpacingAndBraceRules.checkLoopBraces(ctx, tree, tree.getStatement(), "do");
        return super.visitDoWhileLoop(tree, unused);
    }

    @Override
    public Void visitBlock(BlockTree block, Void unused) {
        SpacingAndBraceRules.checkStatementSpacing(ctx, block.getStatements());
        messages.enterScope();
        try {
            return super.visitBlock(block, unused);
        } finally {
            messages.exitScope();
        }
    }

    @Override
    public Void visitCase(CaseTree branch, Void unused) {
        if (branch.getStatements() != null) {
            SpacingAndBraceRules.checkStatementSpacing(ctx, branch.getStatements());
        }

        return super.visitCase(branch, unused);
    }
}
