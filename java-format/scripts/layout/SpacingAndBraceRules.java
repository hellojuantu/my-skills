import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;

import javax.lang.model.element.Modifier;

import com.sun.source.tree.BlockTree;
import com.sun.source.tree.ClassTree;
import com.sun.source.tree.ExpressionStatementTree;
import com.sun.source.tree.IfTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.StatementTree;
import com.sun.source.tree.Tree;
import com.sun.source.tree.VariableTree;

public class SpacingAndBraceRules {

    private static final Pattern STATIC_MODIFIER = Pattern.compile("\\bstatic\\b");

    private static final Pattern FINAL_MODIFIER  = Pattern.compile("\\bfinal\\b");

    private SpacingAndBraceRules() {
    }

    public static void checkFieldSpacing(LayoutContext ctx, ClassTree owner) {
        Tree previous = null;
        for (Tree member : owner.getMembers()) {
            if (isRegularField(ctx, owner, previous) && isRegularField(ctx, owner, member)) {
                String leftName = ((VariableTree) previous).getName().toString();
                String rightName = ((VariableTree) member).getName().toString();
                boolean bothStaticFinal = explicitStaticFinal(ctx, previous) && explicitStaticFinal(ctx, member);
                String rule = bothStaticFinal ? "static-field" : "field";
                ctx.reportPair(rule, previous, member, leftName + ":" + rightName);
            }

            previous = member;
        }
    }

    public static void checkIfBraces(LayoutContext ctx, IfTree tree) {
        Tree body = tree.getThenStatement();
        if (body != null && body.getKind() != Tree.Kind.BLOCK) {
            ctx.reportSpan("brace", tree, body, "if");
        }

        Tree elseBody = tree.getElseStatement();
        if (elseBody != null && elseBody.getKind() != Tree.Kind.BLOCK && elseBody.getKind() != Tree.Kind.IF) {
            ctx.reportSingle("brace", elseBody, "else");
        }
    }

    public static void checkLoopBraces(LayoutContext ctx, Tree loop, Tree body, String label) {
        if (body != null && body.getKind() != Tree.Kind.BLOCK && body.getKind() != Tree.Kind.EMPTY_STATEMENT) {
            ctx.reportSpan("brace", loop, body, label);
        }
    }

    public static void checkStatementSpacing(LayoutContext ctx, List<? extends StatementTree> statements) {
        StatementTree previous = null;
        for (StatementTree statement : statements) {
            String rule = gapRule(ctx, previous, statement);
            if (rule != null) {
                ctx.reportPair(rule, previous, statement, null);
            }

            previous = statement;
        }
    }

    private static String gapRule(LayoutContext ctx, StatementTree previous, StatementTree statement) {
        if (isIfBlock(previous) && isIfBlock(statement)) {
            return "if-gap";
        }

        if (isEarlyReturnGuard(previous) && statement.getKind() != Tree.Kind.BREAK) {
            return "return-gap";
        }

        if (isEarlyExitGuard(previous) && statement.getKind() != Tree.Kind.BREAK) {
            return "guard-gap";
        }

        if (isIfBlock(previous) && isLoop(statement)) {
            return "if-loop-gap";
        }

        if (isIfElseBlock(previous) && continuesFlow(statement)) {
            return "if-else-gap";
        }

        if (isLoop(previous) && (isIfBlock(statement) || isLoop(statement))) {
            return "loop-block-gap";
        }

        if (previous != null && previous.getKind() == Tree.Kind.TRY && continuesFlow(statement)) {
            return "try-gap";
        }

        if (isLoop(statement) && isMultilineCallStatement(ctx, previous)) {
            return "loop-gap";
        }

        return null;
    }

    private static boolean isMultilineCallStatement(LayoutContext ctx, StatementTree statement) {
        if (!(statement instanceof ExpressionStatementTree expression) || !(expression.getExpression() instanceof MethodInvocationTree)) {
            return false;
        }

        return ctx.line(ctx.start(statement)) < ctx.line(ctx.end(statement) - 1);
    }

    private static boolean isRegularField(LayoutContext ctx, ClassTree owner, Tree tree) {
        if (!(tree instanceof VariableTree field)) {
            return false;
        }

        if (owner.getKind() == Tree.Kind.RECORD && !field.getModifiers().getFlags().contains(Modifier.STATIC)) {
            return false;
        }

        if (owner.getKind() == Tree.Kind.ENUM) {
            return field.getType() != null && ctx.end(field.getType()) >= 0;
        }

        return true;
    }

    private static boolean explicitStaticFinal(LayoutContext ctx, Tree tree) {
        if (!(tree instanceof VariableTree field) || field.getType() == null || !field.getModifiers().getFlags().containsAll(Set.of(Modifier.STATIC, Modifier.FINAL))) {
            return false;
        }

        int start = (int) ctx.start(field);
        int type = (int) ctx.start(field.getType());
        if (start < 0 || type <= start) {
            return false;
        }

        String modifiers = ctx.getSource().substring(start, type);
        return STATIC_MODIFIER.matcher(modifiers).find() && FINAL_MODIFIER.matcher(modifiers).find();
    }

    private static boolean isIfBlock(Tree tree) {
        return tree instanceof IfTree branch && branch.getThenStatement().getKind() == Tree.Kind.BLOCK;
    }

    private static boolean isIfElseBlock(Tree tree) {
        return tree instanceof IfTree branch && branch.getElseStatement() != null && branch.getThenStatement().getKind() == Tree.Kind.BLOCK;
    }

    private static boolean isEarlyReturnGuard(Tree tree) {
        if (!(tree instanceof IfTree branch) || branch.getElseStatement() != null || !(branch.getThenStatement() instanceof BlockTree block)) {
            return false;
        }

        List<? extends StatementTree> statements = block.getStatements();
        return !statements.isEmpty() && statements.get(statements.size() - 1).getKind() == Tree.Kind.RETURN;
    }

    private static boolean isEarlyExitGuard(Tree tree) {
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

    private static boolean isLoop(Tree tree) {
        if (tree == null) {
            return false;
        }

        Tree.Kind kind = tree.getKind();
        return kind == Tree.Kind.FOR_LOOP || kind == Tree.Kind.ENHANCED_FOR_LOOP || kind == Tree.Kind.WHILE_LOOP || kind == Tree.Kind.DO_WHILE_LOOP;
    }

    private static boolean continuesFlow(Tree tree) {
        Tree.Kind kind = tree.getKind();
        return kind != Tree.Kind.RETURN && kind != Tree.Kind.THROW && kind != Tree.Kind.BREAK && kind != Tree.Kind.YIELD;
    }
}
