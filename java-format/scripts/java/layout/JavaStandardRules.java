import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;

import javax.lang.model.element.Element;
import javax.lang.model.element.ElementKind;
import javax.lang.model.element.ExecutableElement;
import javax.lang.model.element.Modifier;
import javax.lang.model.element.TypeElement;
import javax.lang.model.type.TypeKind;
import javax.lang.model.type.TypeMirror;
import javax.lang.model.util.Types;

import com.sun.source.tree.ArrayAccessTree;
import com.sun.source.tree.ArrayTypeTree;
import com.sun.source.tree.AssignmentTree;
import com.sun.source.tree.BinaryTree;
import com.sun.source.tree.CaseTree;
import com.sun.source.tree.ClassTree;
import com.sun.source.tree.ConditionalExpressionTree;
import com.sun.source.tree.EnhancedForLoopTree;
import com.sun.source.tree.ExpressionTree;
import com.sun.source.tree.IdentifierTree;
import com.sun.source.tree.IfTree;
import com.sun.source.tree.LambdaExpressionTree;
import com.sun.source.tree.LiteralTree;
import com.sun.source.tree.MemberSelectTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.MethodTree;
import com.sun.source.tree.NewClassTree;
import com.sun.source.tree.ReturnTree;
import com.sun.source.tree.StatementTree;
import com.sun.source.tree.SwitchTree;
import com.sun.source.tree.Tree;
import com.sun.source.tree.TryTree;
import com.sun.source.tree.VariableTree;
import com.sun.source.util.JavacTask;
import com.sun.source.util.TreePath;
import com.sun.source.util.TreePathScanner;
import com.sun.source.util.Trees;

public class JavaStandardRules extends TreePathScanner<Void, Void> {

    private static final Set<String> INTEGERS = Set.of("java.lang.Long", "java.lang.Integer", "java.lang.Short", "java.lang.Byte");

    private static final Set<String> POOLS = Set.of(
        "newFixedThreadPool",
        "newCachedThreadPool",
        "newSingleThreadExecutor",
        "newScheduledThreadPool",
        "newSingleThreadScheduledExecutor");

    private static final Pattern QUOTED = Pattern.compile("'[^']*'");

    private final LayoutContext ctx;

    private final Trees trees;

    private final Types types;

    private final TypeMirror collection;

    private final TypeMirror map;

    public JavaStandardRules(LayoutContext ctx, Trees trees, JavacTask task) {
        this.ctx = ctx;
        this.trees = trees;
        this.types = task.getTypes();
        this.collection = types.erasure(task.getElements().getTypeElement("java.util.Collection").asType());
        this.map = types.erasure(task.getElements().getTypeElement("java.util.Map").asType());
    }

    private String type(Tree tree) {
        TypeMirror mirror = trees.getTypeMirror(new TreePath(getCurrentPath(), tree));
        if (mirror == null || mirror.getKind() == TypeKind.ERROR) {
            return "";
        }

        return types.erasure(mirror).toString();
    }

    private static String owner(Element element) {
        if (element instanceof ExecutableElement method && method.getEnclosingElement() instanceof TypeElement owner) {
            return owner.getQualifiedName().toString();
        }

        return "";
    }

    @Override
    public Void visitMethod(MethodTree method, Void unused) {
        if (method.getName().contentEquals("equals") && method.getParameters().size() == 1) {
            checkHashCode(method);
        }

        return super.visitMethod(method, unused);
    }

    private void checkHashCode(MethodTree method) {
        Element symbol = trees.getElement(getCurrentPath());
        if (!(symbol instanceof ExecutableElement equals) || !(equals.getEnclosingElement() instanceof TypeElement owner)) {
            return;
        }

        if (owner.getKind() != ElementKind.CLASS || equals.getReturnType().getKind() != TypeKind.BOOLEAN) {
            return;
        }

        String parameter = equals.getParameters().get(0).asType().toString();
        if (!parameter.equals("java.lang.Object")) {
            return;
        }

        for (Element member : owner.getEnclosedElements()) {
            if (member instanceof ExecutableElement other && other.getSimpleName().contentEquals("hashCode") && other.getParameters().isEmpty()) {
                return;
            }
        }

        ctx.reportStart("equals-hash-code", method, "Check the hashCode contract when overriding equals. Verify inherited or generated implementations.");
    }

    @Override
    public Void visitArrayAccess(ArrayAccessTree access, Void unused) {
        ExpressionTree array = access.getExpression();
        if (array instanceof MethodInvocationTree call && call.getMethodSelect() instanceof MemberSelectTree select) {
            Element element = trees.getElement(new TreePath(getCurrentPath(), array));
            if (select.getIdentifier().contentEquals("split") && owner(element).equals("java.lang.String")) {
                ctx.reportSingle("split-index", access, "Validate split length before indexing. Trailing empty values can be discarded.");
            }
        }

        return super.visitArrayAccess(access, unused);
    }

    @Override
    public Void visitVariable(VariableTree variable, Void unused) {
        Tree declaration = variable.getType();
        if (declaration instanceof ArrayTypeTree && ctx.end(declaration) > ctx.start(variable)) {
            String text = ctx.getSource().substring((int) ctx.start(variable), (int) ctx.end(declaration));
            String name = Pattern.quote(variable.getName().toString());
            if (text.matches("(?s).*\\b" + name + "\\s*\\[\\s*]\\s*$")) {
                ctx.reportSingle("array-declaration", declaration, "Place array brackets on the type, before the variable name.");
            }
        }

        Set<Modifier> flags = variable.getModifiers().getFlags();
        boolean shared = flags.contains(Modifier.STATIC);
        Tree parent = getCurrentPath().getParentPath().getLeaf();
        if (!shared && parent.getKind() == Tree.Kind.ENUM) {
            if (!flags.contains(Modifier.PRIVATE) || !flags.contains(Modifier.FINAL)) {
                ctx.reportStart("enum-field", variable, "Keep enum instance fields private and final. Check mutability of referenced objects.");
            }
        }

        if (shared && declaration != null && "java.text.SimpleDateFormat".equals(type(declaration))) {
            ctx.reportStart("shared-date-format", variable, "Check shared SimpleDateFormat access. Prefer an immutable DateTimeFormatter.");
        }

        return super.visitVariable(variable, unused);
    }

    @Override
    public Void visitLiteral(LiteralTree literal, Void unused) {
        long end = ctx.end(literal);
        if (end > 0 && (literal.getKind() == Tree.Kind.FLOAT_LITERAL || literal.getKind() == Tree.Kind.DOUBLE_LITERAL)) {
            char suffix = ctx.getSource().charAt((int) end - 1);
            if (suffix == 'f' || suffix == 'd') {
                ctx.reportSingle("floating-suffix", literal, "Use uppercase F or D for floating-point literals.");
            }
        }

        return super.visitLiteral(literal, unused);
    }

    @Override
    public Void visitReturn(ReturnTree statement, Void unused) {
        Tree child = statement;
        for (TreePath path = getCurrentPath().getParentPath(); path != null; path = path.getParentPath()) {
            Tree parent = path.getLeaf();
            if (parent instanceof LambdaExpressionTree || parent instanceof MethodTree || parent instanceof ClassTree) {
                break;
            }

            if (parent instanceof TryTree attempt && attempt.getFinallyBlock() == child) {
                ctx.reportStart("finally-return", statement, "A return in finally overrides the result or exception from try.");
                break;
            }

            child = parent;
        }

        return super.visitReturn(statement, unused);
    }

    @Override
    public Void visitSwitch(SwitchTree statement, Void unused) {
        List<? extends CaseTree> cases = statement.getCases();
        for (int index = 1; index < cases.size(); index++) {
            List<? extends StatementTree> body = cases.get(index - 1).getStatements();
            if (body == null || body.isEmpty()) {
                continue;
            }

            StatementTree last = body.get(body.size() - 1);
            if (last.getKind() != Tree.Kind.EXPRESSION_STATEMENT && last.getKind() != Tree.Kind.VARIABLE) {
                continue;
            }

            int end = (int) ctx.end(last);
            int next = (int) ctx.start(cases.get(index));
            String source = ctx.getSource();
            if (end > 0 && next >= end && source.substring(end, next).isBlank()) {
                ctx.reportSingle("switch-fallthrough", last, "Check that falling through to the next case is intentional. Document it or terminate this case.");
            }
        }

        return super.visitSwitch(statement, unused);
    }

    @Override
    public Void visitAssignment(AssignmentTree assignment, Void unused) {
        Tree child = assignment;
        for (TreePath path = getCurrentPath().getParentPath(); path != null; path = path.getParentPath()) {
            Tree parent = path.getLeaf();
            boolean branchTest = parent instanceof IfTree branch && branch.getCondition() == child;
            boolean ternaryTest = parent instanceof ConditionalExpressionTree choice && choice.getCondition() == child;
            if (branchTest || ternaryTest) {
                ctx.reportSingle("condition-assignment", assignment, "Check the assignment in this condition. Preserve short-circuit behavior if extracting it.");
                break;
            }

            if (!(parent instanceof ExpressionTree) || parent instanceof LambdaExpressionTree) {
                break;
            }

            child = parent;
        }

        return super.visitAssignment(assignment, unused);
    }

    @Override
    public Void visitBinary(BinaryTree binary, Void unused) {
        ExpressionTree left = binary.getLeftOperand();
        ExpressionTree right = binary.getRightOperand();
        if (binary.getKind() == Tree.Kind.EQUAL_TO || binary.getKind() == Tree.Kind.NOT_EQUAL_TO) {
            String first = type(left);
            String second = type(right);
            if (INTEGERS.contains(first) && first.equals(second)) {
                ctx.reportSingle("boxed-equality", binary, "Boxed integer identity may differ from value equality. Check null semantics.");
            } else if (floating(first) || floating(second)) {
                ctx.reportSingle("floating-equality", binary, "Check exact floating-point equality against the required precision.");
            }

            if (sizeAndZero(left, right) || sizeAndZero(right, left)) {
                ctx.reportSingle("collection-size", binary, "Use isEmpty() or its negation to express emptiness.");
            }
        }

        return super.visitBinary(binary, unused);
    }

    private static boolean floating(String type) {
        return type.equals("double") || type.equals("float");
    }

    private boolean sizeAndZero(ExpressionTree value, ExpressionTree zero) {
        if (!(zero instanceof LiteralTree literal) || !Integer.valueOf(0).equals(literal.getValue())) {
            return false;
        }

        if (!(value instanceof MethodInvocationTree call) || !call.getArguments().isEmpty()) {
            return false;
        }

        return call.getMethodSelect() instanceof MemberSelectTree select
            && select.getIdentifier().contentEquals("size") && container(select.getExpression());
    }

    private boolean container(ExpressionTree receiver) {
        TypeMirror mirror = trees.getTypeMirror(new TreePath(getCurrentPath(), receiver));
        if (mirror == null || mirror.getKind() != TypeKind.DECLARED) {
            return false;
        }

        TypeMirror raw = types.erasure(mirror);
        return types.isSubtype(raw, collection) || types.isSubtype(raw, map);
    }

    @Override
    public Void visitNewClass(NewClassTree creation, Void unused) {
        String name = owner(trees.getElement(getCurrentPath()));
        List<? extends ExpressionTree> args = creation.getArguments();
        String argumentType = args.isEmpty() ? "" : type(args.get(0));
        if (name.equals("java.math.BigDecimal") && floating(argumentType)) {
            ctx.reportSingle("decimal-constructor", creation, "Check binary rounding. Prefer the source decimal text or BigDecimal.valueOf(double).");
        }

        if (name.equals("java.lang.Thread")) {
            ctx.reportStart("direct-thread", creation, "Check thread ownership, naming and shutdown. Consider a managed executor.");
        }

        if (name.equals("java.text.SimpleDateFormat")) {
            checkDate(args);
        }

        return super.visitNewClass(creation, unused);
    }

    private void checkDate(List<? extends ExpressionTree> args) {
        if (args.isEmpty() || !(args.get(0) instanceof LiteralTree literal) || !(literal.getValue() instanceof String text)) {
            return;
        }

        String pattern = QUOTED.matcher(text).replaceAll("");
        if (pattern.contains("Y") && (pattern.contains("M") || pattern.contains("d"))) {
            ctx.reportSingle("week-year", literal, "Week-based year with calendar month or day can change the year near New Year.");
        }
    }

    @Override
    public Void visitMethodInvocation(MethodInvocationTree call, Void unused) {
        Element method = trees.getElement(getCurrentPath());
        String name = owner(method);
        List<? extends ExpressionTree> args = call.getArguments();
        String action = method == null ? "" : method.getSimpleName().toString();
        switch (name + "." + action) {
            case "java.math.BigDecimal.equals" ->
                ctx.reportSingle("decimal-equality", call, "BigDecimal.equals includes scale. Check whether numeric comparison is intended.");
            case "java.time.format.DateTimeFormatter.ofPattern", "java.text.SimpleDateFormat.applyPattern" -> checkDate(args);
            case "java.util.stream.Collectors.toMap" -> {
                if (args.size() == 2) {
                    ctx.reportSingle("map-merge", call, "Duplicate keys throw. Confirm uniqueness or define an explicit merge policy.");
                }
            }
            case "java.util.regex.Pattern.compile" -> {
                if (!args.isEmpty() && args.get(0) instanceof LiteralTree && inMethod()) {
                    ctx.reportSingle("repeated-pattern", call, "Consider compiling this constant regular expression once.");
                }
            }
            default -> {
                if (name.equals("java.util.concurrent.Executors") && POOLS.contains(action)) {
                    ctx.reportSingle("executor-factory", call, "Review thread and queue limits, naming and rejection policy.");
                }
            }
        }

        if (call.getMethodSelect() instanceof MemberSelectTree select && Set.of("add", "remove", "clear", "addAll").contains(action)) {
            checkMutation(select.getExpression(), call, select.getIdentifier().contentEquals("add"));
        }

        return super.visitMethodInvocation(call, unused);
    }

    private boolean inMethod() {
        for (Tree tree : getCurrentPath()) {
            if (tree instanceof MethodTree) {
                return true;
            }

            if (tree instanceof ClassTree) {
                break;
            }
        }

        return false;
    }

    private static boolean fixedList(Element target) {
        if (!(target instanceof ExecutableElement method)) {
            return false;
        }

        return owner(method).equals("java.util.Arrays") && method.getSimpleName().contentEquals("asList");
    }

    private void checkMutation(ExpressionTree receiver, MethodInvocationTree call, boolean adding) {
        TreePath path = new TreePath(getCurrentPath(), call.getMethodSelect());
        Element target = trees.getElement(new TreePath(path, receiver));
        if (adding && fixedList(target)) {
            ctx.reportSingle("fixed-list-mutation", call, "Arrays.asList has fixed size. Copy to a mutable list before adding.");
        }

        if (!(receiver instanceof IdentifierTree) || target == null || !container(receiver)) {
            return;
        }

        for (TreePath parent = getCurrentPath(); parent != null; parent = parent.getParentPath()) {
            Tree tree = parent.getLeaf();
            if (tree instanceof LambdaExpressionTree || tree instanceof ClassTree) {
                break;
            }

            if (tree instanceof EnhancedForLoopTree loop && loop.getExpression() instanceof IdentifierTree
                && trees.getElement(new TreePath(parent, loop.getExpression())) == target) {
                ctx.reportSingle("foreach-mutation", call, "Structural changes to the iterated collection can invalidate its iterator.");
                break;
            }
        }
    }
}
