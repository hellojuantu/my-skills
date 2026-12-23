import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

import javax.lang.model.element.Modifier;

import com.sun.source.tree.BinaryTree;
import com.sun.source.tree.ClassTree;
import com.sun.source.tree.ConditionalExpressionTree;
import com.sun.source.tree.ExpressionTree;
import com.sun.source.tree.IdentifierTree;
import com.sun.source.tree.LambdaExpressionTree;
import com.sun.source.tree.LiteralTree;
import com.sun.source.tree.MemberSelectTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.MethodTree;
import com.sun.source.tree.NewClassTree;
import com.sun.source.tree.ParenthesizedTree;
import com.sun.source.tree.Tree;
import com.sun.source.tree.TypeCastTree;
import com.sun.source.tree.UnaryTree;
import com.sun.source.tree.VariableTree;
import com.sun.source.util.TreeScanner;

public class CallAndExpressionRules {

    public static final String       RESOURCE_PATH     = "Load test files with getClass().getResource(...) or getResourceAsStream(...). "
                                                         + "Paths from the working directory or user.dir break outside the module directory.";

    private static final Set<String> PRINT_METHODS     = Set.of("print", "println", "printf");

    private static final Set<String> MESSAGE_METHODS   = Set.of("getMessage", "getLocalizedMessage", "toString");

    private static final Set<Tree.Kind> NUMERIC_OPS    = Set.of(Tree.Kind.MULTIPLY, Tree.Kind.DIVIDE, Tree.Kind.REMAINDER, Tree.Kind.MINUS);

    private static final Pattern     LOGGER_NAME       = Pattern.compile("(?i)log(ger)?");

    private static final Pattern     ENUM_VALUE        = Pattern.compile("(?i)(?:.*\\.)?(?:get)?(?:action|status|intent|state|deliveryState|paymentStatus)(?:\\(\\))?");

    private static final Pattern     CONVERSION        = Pattern.compile("parse(?:Unsigned)?(?:Int|Long|Float|Double|Short|Byte|Boolean)?|convert(?:Value|To[A-Z]\\w*)?|to[A-Z]\\w*");

    private CallAndExpressionRules() {
    }

    public static boolean isMainMethod(MethodTree method) {
        Set<Modifier> flags = method.getModifiers().getFlags();
        return method.getName().contentEquals("main") && flags.contains(Modifier.PUBLIC) && flags.contains(Modifier.STATIC) && method.getReturnType() != null
               && "void".equals(method.getReturnType().toString()) && method.getParameters().size() == 1
               && Set.of("String[]", "java.lang.String[]").contains(method.getParameters().get(0).getType().toString());
    }

    public static void checkTernary(LayoutContext ctx, ConditionalExpressionTree choice) {
        long start = ctx.start(choice);
        long end = ctx.end(choice);
        if (start >= 0 && end > start && (ctx.line(start) != ctx.line(end - 1) || complexChoice(choice))) {
            ctx.reportSingle("complex-ternary", choice, "Keep a simple choice on one line. Name a compound condition or use an if statement.");
        }
    }

    public static void checkNegatedHelper(LayoutContext ctx, UnaryTree unary) {
        if (unary.getKind() != Tree.Kind.LOGICAL_COMPLEMENT) {
            return;
        }

        String positive = positiveForm(ctx, unary.getExpression());
        if (positive != null) {
            ctx.reportSingle("negated-helper", unary, "Use " + positive + "(...) instead of negating the helper.");
        }
    }

    public static void checkLogicalCondition(LayoutContext ctx, BinaryTree binary, boolean inCondition) {
        boolean logical = binary.getKind() == Tree.Kind.CONDITIONAL_AND || binary.getKind() == Tree.Kind.CONDITIONAL_OR;
        if (!inCondition && mixesOperators(binary)) {
            ctx.reportSingle("mixed-logic", binary, "Group && and || explicitly with parentheses to show which conditions belong together.");
        }

        if (logical && !inCondition && logicalTerms(binary) >= 4) {
            ctx.reportSingle("complex-condition", binary, "Separate independent guards or name the business condition.");
        }
    }

    private static boolean mixesOperators(ExpressionTree expression) {
        if (expression instanceof ParenthesizedTree group) {
            return mixesOperators(group.getExpression());
        }

        if (!(expression instanceof BinaryTree binary)) {
            return false;
        }

        ExpressionTree left = binary.getLeftOperand();
        ExpressionTree right = binary.getRightOperand();
        // A parenthesized operand is an explicit group, but can still mix operators inside it.
        if (binary.getKind() == Tree.Kind.CONDITIONAL_OR
            && (left.getKind() == Tree.Kind.CONDITIONAL_AND || right.getKind() == Tree.Kind.CONDITIONAL_AND)) {
            return true;
        }

        boolean logical = binary.getKind() == Tree.Kind.CONDITIONAL_OR || binary.getKind() == Tree.Kind.CONDITIONAL_AND;
        return logical && (mixesOperators(left) || mixesOperators(right));
    }

    private static boolean convertsArgument(ExpressionTree argument) {
        if (!(underlyingValue(argument) instanceof MethodInvocationTree call) || call.getArguments().isEmpty()) {
            return false;
        }

        ExpressionTree select = call.getMethodSelect();
        String name;
        if (select instanceof MemberSelectTree member) {
            name = member.getIdentifier().toString();
            String owner = member.getExpression().toString();
            if (owner.equals("Collectors") || owner.equals("java.util.stream.Collectors")) {
                return false;
            }

            if (name.equals("of") && (owner.equals("ZoneId") || owner.equals("java.time.ZoneId"))) {
                return true;
            }
        } else {
            name = select.toString();
        }

        return !name.equals("toString") && !name.equals("toArray") && CONVERSION.matcher(name).matches();
    }

    public static void checkArguments(LayoutContext ctx, Tree callee, List<? extends ExpressionTree> arguments, Set<String> strings) {
        List<ExpressionTree> calculations = new ArrayList<>();
        boolean longCalculation = false;
        long lastConversionLine = -1;
        for (ExpressionTree argument : arguments) {
            if (convertsArgument(argument) && ctx.start(argument) >= 0 && ctx.line(ctx.start(argument)) != lastConversionLine) {
                ctx.reportSingle("argument-conversion", argument, "Name the parsed or converted value in a local variable before passing it as an argument.");
                lastConversionLine = ctx.line(ctx.start(argument));
            }

            int cost = argumentMathCost(argument, strings);
            if (cost >= 3) {
                calculations.add(argument);
                longCalculation |= cost >= 4;
            }
        }

        if (longCalculation || calculations.size() > 1) {
            long lastLine = -1;
            for (ExpressionTree argument : calculations) {
                long start = ctx.start(argument);
                if (start >= 0 && ctx.line(start) != lastLine) {
                    ctx.reportSingle("complex-argument", argument, "Name complex calculations in local variables before passing them as arguments.");
                    lastLine = ctx.line(start);
                }
            }
        }

        if (arguments.size() >= 3) {
            checkArgumentLines(ctx, callee, arguments);
        }
    }

    public static void checkBooleanFlags(LayoutContext ctx, MethodInvocationTree call, Map<String, MethodTree> localMethods) {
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
            ctx.reportSingle("boolean-flags", call, "Name the boolean arguments for " + String.join(", ", flags) + " before calling " + name + "().");
        }
    }

    public static void checkLiteralKey(LayoutContext ctx, MethodInvocationTree call, Set<String> jsonNodes) {
        if (call.getArguments().size() != 1 || !(call.getMethodSelect() instanceof MemberSelectTree member)) {
            return;
        }

        ExpressionTree receiver = member.getExpression();
        ExpressionTree argument = call.getArguments().get(0);
        String method = member.getIdentifier().toString();
        if (Set.of("path", "get").contains(method) && jsonNodes.contains(receiver.toString()) && argument.getKind() == Tree.Kind.STRING_LITERAL) {
            ctx.reportSingle("json-key", call, "Read fixed JSON fields through a typed model. Keep tree access for dynamic data.");
        }

        if (method.equals("equals") || method.equals("equalsIgnoreCase")) {
            ExpressionTree value = null;
            if (argument.getKind() == Tree.Kind.STRING_LITERAL) {
                value = receiver;
            } else if (receiver.getKind() == Tree.Kind.STRING_LITERAL) {
                value = argument;
            }

            if (value != null && ENUM_VALUE.matcher(value.toString()).matches()) {
                ctx.reportSingle("string-enum", call, "Use an enum for '" + value + "' when its values form a closed set.");
            }
        }
    }

    public static void checkInvocationGuards(LayoutContext ctx, MethodInvocationTree invocation, boolean inMainMethod, String caught, MethodTree currentMethod) {
        if (!inMainMethod && invocation.getMethodSelect() instanceof MemberSelectTree select) {
            String methodName = select.getIdentifier().toString();
            String receiver = select.getExpression().toString();
            if (("System.out".equals(receiver) || "System.err".equals(receiver)) && PRINT_METHODS.contains(methodName)) {
                ctx.reportSingle("debug-output", invocation, receiver + "." + methodName);
            } else if ("printStackTrace".equals(methodName) && invocation.getArguments().isEmpty()) {
                ctx.reportSingle("debug-output", invocation, "printStackTrace");
            }
        }

        if (readsUserDir(invocation)) {
            ctx.reportSingle("test-resource-path", invocation, RESOURCE_PATH);
        }

        if (isLogError(invocation) && dropsThrowable(invocation.getArguments(), caught, currentMethod)) {
            ctx.reportSingle("log-error-throwable", invocation, "Pass the exception as the last argument, log.error(msg, e), so the stack trace is kept.");
        }
    }

    public static ExpressionTree underlyingValue(ExpressionTree expression) {
        if (expression instanceof ParenthesizedTree group) {
            return underlyingValue(group.getExpression());
        }

        if (expression instanceof TypeCastTree cast) {
            return underlyingValue(cast.getExpression());
        }

        return expression;
    }

    public static boolean isVariable(ExpressionTree expression, String name) {
        return underlyingValue(expression) instanceof IdentifierTree id && id.getName().contentEquals(name);
    }

    private static int argumentMathCost(ExpressionTree argument, Set<String> strings) {
        int[] operations = { 0 };
        boolean[] flags = { false, false };
        inspectMath(argument, strings, operations, flags);
        if (!flags[0] || flags[1]) {
            return 0;
        }

        return operations[0];
    }

    private static void inspectMath(ExpressionTree expression, Set<String> strings, int[] operations, boolean[] flags) {
        if (expression instanceof ParenthesizedTree parentheses) {
            inspectMath(parentheses.getExpression(), strings, operations, flags);
        } else if (expression instanceof TypeCastTree cast) {
            inspectMath(cast.getExpression(), strings, operations, flags);
        } else if (expression instanceof UnaryTree unary && (unary.getKind() == Tree.Kind.UNARY_MINUS || unary.getKind() == Tree.Kind.UNARY_PLUS)) {
            inspectMath(unary.getExpression(), strings, operations, flags);
        } else if (expression instanceof MethodInvocationTree) {
            operations[0]++;
        } else if (expression instanceof IdentifierTree identifier) {
            flags[1] |= strings.contains(identifier.getName().toString());
        } else if (expression.getKind() == Tree.Kind.STRING_LITERAL) {
            flags[1] = true;
        } else if (expression instanceof BinaryTree binary) {
            if (NUMERIC_OPS.contains(binary.getKind())) {
                flags[0] = true;
            } else if (binary.getKind() != Tree.Kind.PLUS) {
                return;
            }

            operations[0]++;
            inspectMath(binary.getLeftOperand(), strings, operations, flags);
            inspectMath(binary.getRightOperand(), strings, operations, flags);
        }
    }

    private static boolean complexChoice(ConditionalExpressionTree choice) {
        boolean[] found = { false };
        TreeScanner<Void, Void> scanner = new TreeScanner<>() {

            @Override
            public Void scan(Tree node, Void unused) {
                if (node == null || found[0] || node instanceof LambdaExpressionTree || node instanceof ClassTree) {
                    return null;
                }

                switch (node.getKind()) {
                    case CONDITIONAL_EXPRESSION, CONDITIONAL_AND, CONDITIONAL_OR -> found[0] = true;
                    default -> super.scan(node, unused);
                }

                return null;
            }
        };

        choice.accept(scanner, null);
        return found[0];
    }

    private static String positiveForm(LayoutContext ctx, ExpressionTree expression) {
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

        if ("CollectionUtils".equals(owner) && "isEmpty".equals(method) && !ctx.isSpringCollectionUtils()) {
            return "CollectionUtils.isNotEmpty";
        }

        return null;
    }

    private static int logicalTerms(ExpressionTree expression) {
        if (expression instanceof ParenthesizedTree group) {
            return logicalTerms(group.getExpression());
        }

        if (expression instanceof BinaryTree binary && (binary.getKind() == Tree.Kind.CONDITIONAL_AND || binary.getKind() == Tree.Kind.CONDITIONAL_OR)) {
            return logicalTerms(binary.getLeftOperand()) + logicalTerms(binary.getRightOperand());
        }

        return 1;
    }

    private static void checkArgumentLines(LayoutContext ctx, Tree callee, List<? extends ExpressionTree> arguments) {
        ExpressionTree first = arguments.get(0);
        int opening = (int) ctx.end(callee);
        int start = (int) ctx.start(first);
        if (opening < 0 || start <= opening || ctx.getSource().substring(opening, start).strip().equals("( //")) {
            return;
        }

        int from = 0;
        for (int i = 0; i <= arguments.size(); i++) {
            if (i == arguments.size() || isMultilineCallback(ctx, arguments.get(i))) {
                if (i - from >= 3) {
                    checkArgumentGroup(ctx, arguments.subList(from, i));
                }

                from = i + 1;
            }
        }
    }

    private static void checkArgumentGroup(LayoutContext ctx, List<? extends ExpressionTree> arguments) {
        boolean inline = false;
        boolean wrapped = false;
        ExpressionTree previous = arguments.get(0);
        for (int i = 1; i < arguments.size(); i++) {
            ExpressionTree current = arguments.get(i);
            long end = ctx.end(previous);
            long next = ctx.start(current);
            if (end <= 0 || next < end) {
                return;
            }

            if (ctx.line(end - 1) == ctx.line(next)) {
                inline = true;
            } else {
                wrapped = true;
            }

            previous = current;
        }

        if (inline && wrapped) {
            ctx.reportSpan("mixed-arguments", arguments.get(0), previous, "Keep arguments together or put one argument per line.");
        }
    }

    private static boolean isMultilineCallback(LayoutContext ctx, ExpressionTree argument) {
        boolean callback = argument instanceof LambdaExpressionTree || (argument instanceof NewClassTree creation && creation.getClassBody() != null);
        if (!callback) {
            return false;
        }

        long start = ctx.start(argument);
        long end = ctx.end(argument);
        return start >= 0 && end > start && ctx.line(start) != ctx.line(end - 1);
    }

    private static boolean readsUserDir(MethodInvocationTree invocation) {
        if (!(invocation.getMethodSelect() instanceof MemberSelectTree select) || !select.getIdentifier().contentEquals("getProperty")) {
            return false;
        }

        String receiver = select.getExpression().toString();
        return ("System".equals(receiver) || "java.lang.System".equals(receiver)) && !invocation.getArguments().isEmpty()
               && invocation.getArguments().get(0) instanceof LiteralTree key && "user.dir".equals(key.getValue());
    }

    private static boolean isLogError(MethodInvocationTree invocation) {
        if (!(invocation.getMethodSelect() instanceof MemberSelectTree select) || !select.getIdentifier().contentEquals("error")) {
            return false;
        }

        ExpressionTree receiver = select.getExpression();
        String name = receiver instanceof MemberSelectTree member ? member.getIdentifier().toString() : receiver.toString();
        return LOGGER_NAME.matcher(name).matches();
    }

    private static boolean dropsThrowable(List<? extends ExpressionTree> arguments, String caught, MethodTree currentMethod) {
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

    private static boolean formatsWithoutCause(List<? extends ExpressionTree> arguments, String name) {
        ExpressionTree last = underlyingValue(arguments.get(arguments.size() - 1));
        if (preservesCause(last, name)) {
            return false;
        }

        return arguments.stream().anyMatch(argument -> formatsVariable(argument, name) || messageOf(argument, name));
    }

    private static boolean isThrowableType(Tree type) {
        String name = type.toString();
        return name.endsWith("Exception") || name.endsWith("Error") || name.endsWith("Throwable");
    }

    private static boolean preservesCause(ExpressionTree last, String name) {
        if (last instanceof NewClassTree wrapper && isThrowableType(wrapper.getIdentifier())) {
            return wrapper.getArguments().stream().anyMatch(argument -> isVariable(argument, name));
        }

        return isVariable(last, name);
    }

    private static boolean formatsVariable(ExpressionTree expression, String name) {
        expression = underlyingValue(expression);
        if (expression instanceof BinaryTree binary && binary.getKind() == Tree.Kind.PLUS) {
            return formatsVariable(binary.getLeftOperand(), name) || formatsVariable(binary.getRightOperand(), name);
        }

        return isVariable(expression, name);
    }

    private static boolean mentions(Tree tree, String name) {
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

    private static boolean messageOf(Tree tree, String name) {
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
}
