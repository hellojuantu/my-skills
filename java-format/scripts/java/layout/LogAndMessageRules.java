import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.lang.model.element.Modifier;

import com.sun.source.tree.AssignmentTree;
import com.sun.source.tree.BinaryTree;
import com.sun.source.tree.ExpressionTree;
import com.sun.source.tree.IdentifierTree;
import com.sun.source.tree.LiteralTree;
import com.sun.source.tree.MemberSelectTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.NewClassTree;
import com.sun.source.tree.ParenthesizedTree;
import com.sun.source.tree.ThrowTree;
import com.sun.source.tree.Tree;
import com.sun.source.tree.VariableTree;
import com.sun.source.util.TreeScanner;

public class LogAndMessageRules {

    private static final Set<String> LOG_LEVELS      = Set.of("trace", "debug", "info", "warn", "error");

    private static final Set<String> ROOT_CAUSE_CALL = Set.of("getRootCauseMessage", "getRootedCause");

    private static final Pattern     MESSAGE_PREFIX  = Pattern.compile("(?:\\[[^\\]\\r\\n]*\\]|\\\\[nrtfs]|[^A-Za-z\\\\])*");

    private static final Pattern     TAG_PREFIX      = Pattern.compile("(?:[ \\t]*\\[[^\\]\\r\\n]*\\][ \\t]*)*");

    private static final Pattern     BRACKET_LABEL   = Pattern.compile("\"(?:[ \\t]*\\[[^\\]\\r\\n]+\\])+[ \\t]*\"");

    private static final Pattern     ENGLISH_WORD    = Pattern.compile("[a-z][A-Za-z0-9_]*");

    private static final Pattern     EXCEPTION_PROSE = Pattern.compile("[a-z][A-Za-z0-9]*[ \\t]+[A-Za-z]");

    private static final Pattern     EXCEPTION_TYPE  = Pattern.compile("[A-Z][A-Za-z0-9_$]*(?:Exception|Error)\\Z");

    private static final Pattern     MARKER_CONST    = Pattern.compile("[A-Z][A-Z0-9_]*");

    private static final Pattern     EXCEPTION_VAR   = Pattern.compile("^(?:e|ex|err|error|t|th|throwable|exception|[a-z][A-Za-z0-9]*(?:Exception|Error|Throwable))$");

    private final Deque<Map<String, LiteralTree>> scopes       = new ArrayDeque<>();

    private final Set<LiteralTree>                labelLiterals = new HashSet<>();

    public LogAndMessageRules() {
        scopes.push(new HashMap<>());
    }

    public void enterScope() {
        scopes.push(new HashMap<>());
    }

    public void exitScope() {
        if (scopes.size() > 1) {
            scopes.pop();
        }
    }

    public void registerVariable(LayoutContext ctx, VariableTree variable) {
        String name = variable.getName().toString();
        if (variable.getType() == null || !Set.of("String", "java.lang.String").contains(variable.getType().toString())) {
            scopes.peek().put(name, null);
            return;
        }

        LiteralTree literal = messageLiteral(variable.getInitializer());
        scopes.peek().put(name, literal);
        if (literal != null && variable.getModifiers().getFlags().contains(Modifier.FINAL) && isBracketLabel(ctx, literal)) {
            labelLiterals.add(literal);
        }
    }

    public void registerAssignment(AssignmentTree assignment) {
        if (!(assignment.getVariable() instanceof IdentifierTree id)) {
            return;
        }

        String name = id.getName().toString();
        LiteralTree updated = messageLiteral(assignment.getExpression());
        for (Map<String, LiteralTree> scope : scopes) {
            if (scope.containsKey(name)) {
                LiteralTree prior = scope.put(name, updated);
                if (prior != null) {
                    labelLiterals.remove(prior);
                }

                return;
            }
        }
    }

    public void checkInvocation(LayoutContext ctx, MethodInvocationTree invocation) {
        if (!(invocation.getMethodSelect() instanceof MemberSelectTree select)) {
            return;
        }

        String receiver = select.getExpression().toString().toLowerCase(Locale.ROOT);
        if (!"log".equals(receiver) && !"logger".equals(receiver)) {
            return;
        }

        String method = select.getIdentifier().toString();
        if (!LOG_LEVELS.contains(method)) {
            return;
        }

        List<? extends ExpressionTree> args = invocation.getArguments();
        if (args.isEmpty()) {
            return;
        }

        for (ExpressionTree argument : args) {
            if (!(argument instanceof MethodInvocationTree nested) || !(nested.getMethodSelect() instanceof MemberSelectTree converter)) {
                continue;
            }

            String conversion = converter.getIdentifier().toString();
            if (Set.of("toJSONString", "writeValueAsString", "toJson").contains(conversion)) {
                ctx.reportSingle("log-json", nested, "Review eager JSON serialization in the log call. Prefer the required fields.");
            }
        }

        ExpressionTree message = args.get(0);
        if (message instanceof BinaryTree binary && binary.getKind() == Tree.Kind.PLUS) {
            ctx.reportSingle("log-concatenation", message, "Use logger placeholders for dynamic values and preserve any trailing exception.");
        }

        LiteralTree literal = logMessage(args);
        if (literal != null) {
            checkInitial(ctx, literal, "log");
        }

        if ("error".equals(method)) {
            checkErrorLogStyle(ctx, invocation, args);
        }
    }

    public void checkThrow(LayoutContext ctx, ThrowTree thrown) {
        ExpressionTree expr = CallAndExpressionRules.underlyingValue(thrown.getExpression());
        if (!(expr instanceof NewClassTree creation)) {
            return;
        }

        String typeName = simpleTypeName(creation.getIdentifier().toString());
        if (!EXCEPTION_TYPE.matcher(typeName).matches()) {
            return;
        }

        List<? extends ExpressionTree> args = creation.getArguments();
        if (args.isEmpty()) {
            return;
        }

        LiteralTree literal = messageExpression(args.get(0));
        if (literal == null && args.size() >= 2) {
            literal = messageExpression(args.get(1));
        }

        if (literal != null) {
            checkInitial(ctx, literal, "exception");
        }
    }

    private LiteralTree logMessage(List<? extends ExpressionTree> args) {
        LiteralTree first = messageExpression(args.get(0));
        if (first != null) {
            return first;
        }

        if (args.size() >= 2 && args.get(0) instanceof IdentifierTree marker) {
            String name = marker.getName().toString();
            if (lacksScopedBinding(name) && MARKER_CONST.matcher(name).matches()) {
                return messageExpression(args.get(1));
            }
        }

        return null;
    }

    private LiteralTree messageExpression(ExpressionTree expr) {
        List<ExpressionTree> parts = new ArrayList<>();
        collectConcatParts(expr, parts);
        if (parts.isEmpty()) {
            return null;
        }

        LiteralTree firstLiteral = messageLiteral(parts.get(0));
        if (firstLiteral != null) {
            return firstLiteral;
        }

        if (parts.get(0) instanceof IdentifierTree id) {
            LiteralTree bound = lookupLiteral(id.getName().toString());
            if (parts.size() == 1) {
                return bound;
            }

            if (bound != null && labelLiterals.contains(bound)) {
                return messageLiteral(parts.get(1));
            }
        }

        return null;
    }

    private static void collectConcatParts(ExpressionTree expr, List<ExpressionTree> parts) {
        ExpressionTree unwrapped = unwrapParens(expr);
        if (unwrapped == null) {
            return;
        }

        if (unwrapped instanceof BinaryTree binary && binary.getKind() == Tree.Kind.PLUS) {
            collectConcatParts(binary.getLeftOperand(), parts);
            collectConcatParts(binary.getRightOperand(), parts);
            return;
        }

        parts.add(unwrapped);
    }

    private LiteralTree lookupLiteral(String name) {
        for (Map<String, LiteralTree> scope : scopes) {
            if (scope.containsKey(name)) {
                return scope.get(name);
            }
        }

        return null;
    }

    private boolean lacksScopedBinding(String name) {
        for (Map<String, LiteralTree> scope : scopes) {
            if (scope.containsKey(name)) {
                return false;
            }
        }

        return true;
    }

    private static LiteralTree messageLiteral(ExpressionTree expr) {
        ExpressionTree unwrapped = unwrapParens(expr);
        if (unwrapped == null) {
            return null;
        }

        if (unwrapped instanceof LiteralTree literal && literal.getKind() == Tree.Kind.STRING_LITERAL) {
            return literal;
        }

        if (unwrapped instanceof MethodInvocationTree call && call.getMethodSelect().toString().equals("String.format") && !call.getArguments().isEmpty()) {
            ExpressionTree first = unwrapParens(call.getArguments().get(0));
            if (first instanceof LiteralTree literal && literal.getKind() == Tree.Kind.STRING_LITERAL) {
                return literal;
            }
        }

        return null;
    }

    private static ExpressionTree unwrapParens(ExpressionTree expr) {
        while (expr instanceof ParenthesizedTree group) {
            expr = group.getExpression();
        }

        return expr;
    }

    private static boolean isBracketLabel(LayoutContext ctx, LiteralTree literal) {
        String raw = rawLiteral(ctx, literal);
        return raw != null && BRACKET_LABEL.matcher(raw).matches();
    }

    private static String rawLiteral(LayoutContext ctx, LiteralTree literal) {
        long start = ctx.start(literal);
        long end = ctx.end(literal);
        if (start < 0 || end <= start || end > ctx.getSource().length()) {
            return null;
        }

        return ctx.getSource().substring((int) start, (int) end);
    }

    private static void checkInitial(LayoutContext ctx, LiteralTree literal, String kind) {
        String raw = rawLiteral(ctx, literal);
        if (raw == null || raw.length() < 2) {
            return;
        }

        int quoteWidth = raw.startsWith("\"\"\"") ? 3 : 1;
        if (raw.length() < quoteWidth * 2) {
            return;
        }

        String body = raw.substring(quoteWidth, raw.length() - quoteWidth);
        int initial;
        if ("exception".equals(kind)) {
            Matcher tag = TAG_PREFIX.matcher(body);
            initial = tag.lookingAt() ? tag.end() : 0;
            while (initial < body.length() && Character.isWhitespace(body.charAt(initial))) {
                initial++;
            }

            Matcher prose = EXCEPTION_PROSE.matcher(body);
            prose.region(initial, body.length());
            if (!prose.lookingAt()) {
                return;
            }
        } else {
            Matcher prefix = MESSAGE_PREFIX.matcher(body);
            initial = prefix.lookingAt() ? prefix.end() : 0;
        }

        Matcher wordMatch = ENGLISH_WORD.matcher(body);
        wordMatch.region(initial, body.length());
        if (!wordMatch.lookingAt()) {
            return;
        }

        String word = wordMatch.group();
        String expected = Character.toUpperCase(word.charAt(0)) + word.substring(1);
        long lineNumber = ctx.line(ctx.start(literal) + quoteWidth + initial);
        String detail = "Start the " + kind + " message with '" + expected + "' instead of '" + word + "'.";
        System.out.println(ctx.getSourceFile() + ":message-initial:" + lineNumber + ":" + lineNumber + ":" + detail);
    }

    private static void checkErrorLogStyle(LayoutContext ctx, MethodInvocationTree invocation, List<? extends ExpressionTree> args) {
        if (args.size() < 2 || !(args.get(0) instanceof LiteralTree formatLiteral) || formatLiteral.getKind() != Tree.Kind.STRING_LITERAL) {
            return;
        }

        String raw = rawLiteral(ctx, formatLiteral);
        if (raw == null || raw.startsWith("\"\"\"") || raw.length() < 2) {
            return;
        }

        String fmt = raw.substring(1, raw.length() - 1);
        int placeholders = countPlaceholders(fmt);
        if (args.size() == 3 && placeholders == 1 && args.get(1) instanceof IdentifierTree excId) {
            String excName = excId.getName().toString();
            if (EXCEPTION_VAR.matcher(excName).matches() && hasRootCauseCall(args.get(2))) {
                String message = "Put ExceptionUtils.getRootCauseMessage(" + excName + ") before " + excName
                    + " in log.error so '{}' formats the message and " + excName + " logs the stack trace.";

                ctx.reportSingle("error-log-format", invocation, message);
                return;
            }
        }

        if (args.size() == 2 && placeholders == 0 && args.get(1) instanceof IdentifierTree excId) {
            String excName = excId.getName().toString();
            if (EXCEPTION_VAR.matcher(excName).matches()) {
                String base = stripTrailingDots(fmt);
                String message = "Unify exception error log to log.error(\"" + base + ".msg:{}\", ExceptionUtils.getRootCauseMessage(" + excName + "), " + excName + ").";
                ctx.reportSingle("error-log-format", invocation, message);
            }
        }
    }

    private static int countPlaceholders(String text) {
        int count = 0;
        int index = 0;
        while ((index = text.indexOf("{}", index)) >= 0) {
            count++;
            index += 2;
        }

        return count;
    }

    private static boolean hasRootCauseCall(ExpressionTree expr) {
        boolean[] found = { false };
        new TreeScanner<Void, Void>() {

            @Override
            public Void visitMethodInvocation(MethodInvocationTree call, Void unused) {
                ExpressionTree select = call.getMethodSelect();
                String name = select instanceof MemberSelectTree member ? member.getIdentifier().toString() : select.toString();
                if (ROOT_CAUSE_CALL.contains(name)) {
                    found[0] = true;
                }

                return super.visitMethodInvocation(call, unused);
            }
        }.scan(expr, null);

        return found[0];
    }

    private static String stripTrailingDots(String text) {
        int end = text.length();
        while (end > 0 && text.charAt(end - 1) == '.') {
            end--;
        }

        return text.substring(0, end);
    }

    private static String simpleTypeName(String qualified) {
        int generic = qualified.indexOf('<');
        String base = generic >= 0 ? qualified.substring(0, generic) : qualified;
        int dot = base.lastIndexOf('.');
        return dot >= 0 ? base.substring(dot + 1) : base;
    }
}
