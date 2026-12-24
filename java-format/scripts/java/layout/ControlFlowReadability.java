import com.sun.source.tree.ClassTree;
import com.sun.source.tree.ExpressionTree;
import com.sun.source.tree.IfTree;
import com.sun.source.tree.LambdaExpressionTree;
import com.sun.source.tree.MemberSelectTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.Tree;
import com.sun.source.util.TreeScanner;

public class ControlFlowReadability extends TreeScanner<Void, Integer> {

    private final LayoutContext ctx;

    public ControlFlowReadability(LayoutContext ctx) {
        this.ctx = ctx;
    }

    @Override
    public Void scan(Tree tree, Integer depth) {
        if (tree == null) {
            return null;
        }

        switch (tree.getKind()) {
            case CLASS, RECORD, ENUM, INTERFACE, ANNOTATION_TYPE, LAMBDA_EXPRESSION, METHOD -> depth = 0;
            case IF, TRY, FOR_LOOP, ENHANCED_FOR_LOOP, WHILE_LOOP, DO_WHILE_LOOP, SWITCH, SWITCH_EXPRESSION -> {
                if (++depth == 3) {
                    ctx.reportStart("deep-nesting", tree, "Consider a guard clause or a separate operation before nesting a third control structure.");
                }
            }
            default -> {
            }
        }

        return super.scan(tree, depth);
    }

    @Override
    public Void visitIf(IfTree tree, Integer depth) {
        while (true) {
            checkCondition(tree.getCondition());
            scan(tree.getCondition(), depth);
            scan(tree.getThenStatement(), depth);
            if (!(tree.getElseStatement() instanceof IfTree next)) {
                return scan(tree.getElseStatement(), depth);
            }

            tree = next;
        }
    }

    private void checkCondition(ExpressionTree condition) {
        ConditionCalls calls = new ConditionCalls();
        calls.scan(condition, 0);
        if (calls.deep) {
            ctx.reportSingle("nested-condition-call", condition, "Name nested lookups in the condition. Preserve null guards and short-circuit evaluation.");
        } else if (calls.comparisons >= 2) {
            ctx.reportSingle("compound-comparison", condition, "Give the comparisons meaningful names without changing short-circuit evaluation.");
        }
    }

    private static final class ConditionCalls extends TreeScanner<Void, Integer> {
        private boolean deep;

        private int comparisons;

        @Override
        public Void visitMethodInvocation(MethodInvocationTree call, Integer depth) {
            deep |= depth >= 2;
            if (comparesComputedValues(call)) {
                comparisons++;
            }

            return super.visitMethodInvocation(call, depth + 1);
        }

        private static boolean comparesComputedValues(MethodInvocationTree call) {
            if (!(call.getMethodSelect() instanceof MemberSelectTree select)) {
                return false;
            }

            String name = select.getIdentifier().toString();
            if (!name.equals("equals") && !name.equals("equalsIgnoreCase")) {
                return false;
            }

            long computed = call.getArguments().stream().filter(ConditionCalls::isCall).count();
            return computed >= 2 || (computed == 1 && isCall(select.getExpression()));
        }

        private static boolean isCall(ExpressionTree value) {
            return CallAndExpressionRules.underlyingValue(value) instanceof MethodInvocationTree;
        }

        @Override
        public Void visitLambdaExpression(LambdaExpressionTree lambda, Integer depth) {
            return null;
        }

        @Override
        public Void visitClass(ClassTree tree, Integer depth) {
            return null;
        }
    }
}
