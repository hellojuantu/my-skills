import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import javax.lang.model.element.Modifier;

import com.sun.source.tree.ClassTree;
import com.sun.source.tree.ExpressionTree;
import com.sun.source.tree.IdentifierTree;
import com.sun.source.tree.MemberReferenceTree;
import com.sun.source.tree.MemberSelectTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.MethodTree;
import com.sun.source.tree.ParenthesizedTree;
import com.sun.source.tree.Tree;
import com.sun.source.tree.UnaryTree;
import com.sun.source.util.TreeScanner;

/** Reports private boolean methods whose every call site is negated as !method(). */
public class InvertedBooleanRules {

    private InvertedBooleanRules() {
    }

    public static void check(LayoutContext ctx, ClassTree owner, Map<String, MethodTree> localMethods) {
        Map<String, MethodTree> methods = privateBooleanMethods(localMethods);
        if (methods.isEmpty()) {
            return;
        }

        Set<MethodInvocationTree> inverted = Collections.newSetFromMap(new IdentityHashMap<>());
        Map<String, List<MethodInvocationTree>> calls = new HashMap<>();
        Set<String> referenced = new HashSet<>();
        Set<String> blocked = new HashSet<>();
        scanOwner(owner, methods, inverted, calls, referenced, blocked);
        for (Map.Entry<String, MethodTree> entry : methods.entrySet()) {
            if (referenced.contains(entry.getKey()) || blocked.contains(entry.getKey())) {
                continue;
            }

            List<MethodInvocationTree> sites = calls.get(entry.getKey());
            if (sites == null || sites.isEmpty() || !inverted.containsAll(sites)) {
                continue;
            }

            String message = "Calls to boolean method '" + entry.getValue().getName() + "()' are always inverted";
            ctx.reportSingle("inverted-boolean", entry.getValue(), message);
            for (MethodInvocationTree site : sites) {
                ctx.reportSingle("inverted-boolean", site, message);
            }
        }
    }

    private static Map<String, MethodTree> privateBooleanMethods(Map<String, MethodTree> localMethods) {
        Map<String, MethodTree> methods = new HashMap<>();
        for (MethodTree method : localMethods.values()) {
            if (method != null && method.getModifiers().getFlags().contains(Modifier.PRIVATE) && "boolean".equals(method.getReturnType().toString())) {
                methods.put(method.getName() + "#" + method.getParameters().size(), method);
            }
        }

        return methods;
    }

    private static void scanOwner(ClassTree owner, Map<String, MethodTree> methods, Set<MethodInvocationTree> inverted,
                                  Map<String, List<MethodInvocationTree>> calls, Set<String> referenced, Set<String> blocked) {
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
                    ExpressionTree expression = unwrapParentheses(unary.getExpression());
                    if (expression instanceof UnaryTree inner && inner.getKind() == Tree.Kind.LOGICAL_COMPLEMENT) {
                        return scan(inner.getExpression(), unused);
                    }

                    if (expression instanceof MethodInvocationTree invocation) {
                        inverted.add(invocation);
                    }
                }

                return super.visitUnary(unary, unused);
            }

            @Override
            public Void visitMethodInvocation(MethodInvocationTree invocation, Void unused) {
                String key = callKey(owner, invocation);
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
        }.scan(owner.getMembers(), null);
    }

    private static ExpressionTree unwrapParentheses(ExpressionTree expression) {
        while (expression instanceof ParenthesizedTree parenthesized) {
            expression = parenthesized.getExpression();
        }

        return expression;
    }

    private static String callKey(ClassTree owner, MethodInvocationTree invocation) {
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

    private static String anyKey(MethodInvocationTree invocation) {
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
}
