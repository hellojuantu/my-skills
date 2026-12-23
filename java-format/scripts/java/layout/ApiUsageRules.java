import java.util.HashSet;
import java.util.Set;

import javax.lang.model.element.Element;
import javax.lang.model.element.ElementKind;
import javax.lang.model.element.ExecutableElement;
import javax.lang.model.element.Modifier;
import javax.lang.model.element.TypeElement;
import javax.lang.model.type.TypeKind;
import javax.lang.model.type.TypeMirror;
import javax.lang.model.util.Elements;
import javax.lang.model.util.Types;

import com.sun.source.tree.BlockTree;
import com.sun.source.tree.ClassTree;
import com.sun.source.tree.ExpressionStatementTree;
import com.sun.source.tree.ExpressionTree;
import com.sun.source.tree.LambdaExpressionTree;
import com.sun.source.tree.MemberSelectTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.MethodTree;
import com.sun.source.tree.NewClassTree;
import com.sun.source.tree.Tree;
import com.sun.source.tree.TryTree;
import com.sun.source.tree.TypeCastTree;
import com.sun.source.tree.VariableTree;
import com.sun.source.util.JavacTask;
import com.sun.source.util.TreePath;
import com.sun.source.util.TreePathScanner;
import com.sun.source.util.Trees;

public class ApiUsageRules extends TreePathScanner<Void, Void> {

    private final LayoutContext ctx;

    private final Trees trees;

    private final Elements elements;

    private final Types types;

    private Set<Element> cleaned = new HashSet<>();

    public ApiUsageRules(LayoutContext ctx, Trees trees, JavacTask task) {
        this.ctx = ctx;
        this.trees = trees;
        this.elements = task.getElements();
        this.types = task.getTypes();
    }

    @Override
    public Void visitMethod(MethodTree method, Void unused) {
        Element symbol = trees.getElement(getCurrentPath());
        if (symbol instanceof ExecutableElement executable && symbol.getKind() == ElementKind.METHOD) {
            checkOverride(method, executable);
        }

        return super.visitMethod(method, unused);
    }

    private void checkOverride(MethodTree method, ExecutableElement symbol) {
        Set<Modifier> flags = symbol.getModifiers();
        if (flags.contains(Modifier.PRIVATE) || flags.contains(Modifier.STATIC) || method.getBody() == null) {
            return;
        }

        if (LayoutContext.annotated(method.getModifiers(), Set.of("Override"))) {
            return;
        }

        TypeElement owner = (TypeElement) symbol.getEnclosingElement();
        for (TypeMirror base : types.directSupertypes(owner.asType())) {
            if (base.getKind() != TypeKind.DECLARED || !(types.asElement(base) instanceof TypeElement parent)) {
                continue;
            }

            if (overrides(symbol, owner, parent)) {
                ctx.reportStart("missing-override", method, "Mark this overriding method with @Override.");
                return;
            }
        }
    }

    private boolean overrides(ExecutableElement symbol, TypeElement owner, TypeElement parent) {
        for (Element member : elements.getAllMembers(parent)) {
            if (member.getKind() != ElementKind.METHOD || !member.getSimpleName().equals(symbol.getSimpleName())) {
                continue;
            }

            if (elements.overrides(symbol, (ExecutableElement) member, owner)) {
                return true;
            }
        }

        return false;
    }

    @Override
    public Void visitVariable(VariableTree variable, Void unused) {
        Element field = trees.getElement(getCurrentPath());
        if (field != null && field.getKind() == ElementKind.FIELD && field.asType().getKind() == TypeKind.DECLARED) {
            checkField(variable, field);
        }

        return super.visitVariable(variable, unused);
    }

    private void checkField(VariableTree tree, Element field) {
        String name = types.erasure(field.asType()).toString();
        if (name.equals("java.lang.ThreadLocal") && !field.getModifiers().containsAll(Set.of(Modifier.STATIC, Modifier.FINAL))) {
            ctx.reportStart("thread-local-field", tree, "Review ThreadLocal ownership. Prefer a stable static final key for shared context.");
        }

        if (Set.of("java.sql.Date", "java.sql.Time", "java.sql.Timestamp").contains(name)) {
            ctx.reportStart("jdbc-time-field", tree, "Keep JDBC time types at the persistence boundary. Check precision and time zone.");
        }
    }

    @Override
    public Void visitNewClass(NewClassTree creation, Void unused) {
        Element constructor = trees.getElement(getCurrentPath());
        Element owner = constructor == null ? null : constructor.getEnclosingElement();
        if (owner instanceof TypeElement type && type.getQualifiedName().contentEquals("java.util.Timer")) {
            ctx.reportStart("timer-thread", creation, "Review single-thread timer failure behavior. Consider a scheduled executor.");
        }

        return super.visitNewClass(creation, unused);
    }

    @Override
    public Void visitMethodInvocation(MethodInvocationTree call, Void unused) {
        Element symbol = trees.getElement(getCurrentPath());
        if (symbol instanceof ExecutableElement method && method.getKind() == ElementKind.METHOD) {
            String owner = method.getEnclosingElement().toString();
            String name = method.getSimpleName().toString();
            if (elements.isDeprecated(method)) {
                ctx.reportSingle("deprecated-call", call.getMethodSelect(), "Check the supported replacement for this deprecated method.");
            }

            if (call.getMethodSelect() instanceof MemberSelectTree select) {
                checkReceiver(call, select, method, owner, name);
            }

            MethodTree declaration = trees.getTree(method);
            if (declaration != null && DeclarationRules.isTest(declaration)) {
                ctx.reportSingle("test-calls-test", call, "Extract shared setup instead of invoking another test.");
            }
        }

        return super.visitMethodInvocation(call, unused);
    }

    private void checkReceiver(MethodInvocationTree call, MemberSelectTree select, ExecutableElement method, String owner, String name) {
        ExpressionTree receiver = select.getExpression();
        TreePath receiverPath = new TreePath(new TreePath(getCurrentPath(), select), receiver);
        Element target = trees.getElement(receiverPath);
        if (method.getModifiers().contains(Modifier.STATIC) && target != null && !(target instanceof TypeElement)) {
            ctx.reportSingle("static-via-instance", select, "Qualify this static method with its declaring type.");
        }

        String api = owner + "." + name;
        if (api.equals("java.util.Date.getTime") && receiver instanceof NewClassTree date && date.getArguments().isEmpty()) {
            ctx.reportSingle("current-millis", call, "Use System.currentTimeMillis() to read the current epoch milliseconds.");
        }

        if (api.equals("java.lang.ThreadLocal.set") && target != null && missingCleanup(target)) {
            ctx.reportSingle("thread-local-cleanup", call, "Verify remove() in finally or cleanup by the enclosing request scope.");
        }

        if (Set.of("lock", "lockInterruptibly").contains(name) && subtype(receiverPath, "java.util.concurrent.locks.Lock")) {
            checkLock(call, target);
        }

        if (name.equals("toArray") && call.getArguments().isEmpty() && subtype(receiverPath, "java.util.Collection")) {
            Tree parent = getCurrentPath().getParentPath().getLeaf();
            if (parent instanceof TypeCastTree cast && cast.getType().getKind() == Tree.Kind.ARRAY_TYPE) {
                checkArrayCast(cast);
            }
        }

        if (receiver instanceof MethodInvocationTree && target instanceof ExecutableElement factory) {
            checkFactory(call, factory, name);
        }
    }

    private boolean subtype(TreePath path, String type) {
        TypeMirror value = trees.getTypeMirror(path);
        TypeMirror base = elements.getTypeElement(type).asType();
        return value != null && value.getKind() == TypeKind.DECLARED && types.isSubtype(types.erasure(value), types.erasure(base));
    }

    private void checkArrayCast(TypeCastTree cast) {
        String type = cast.getType().toString();
        if (!type.equals("Object[]") && !type.equals("java.lang.Object[]")) {
            ctx.reportSingle("to-array-cast", cast, "Pass a typed array or array factory to toArray instead of casting Object[].");
        }
    }

    private void checkFactory(MethodInvocationTree call, ExecutableElement factory, String action) {
        String source = factory.getEnclosingElement() + "." + factory.getSimpleName();
        if (source.equals("java.util.Arrays.asList") && Set.of("clear", "remove", "addAll").contains(action)) {
            ctx.reportSingle("fixed-list-change", call, "Arrays.asList has fixed size. Check this structural mutation.");
        }

        if (!Set.of("add", "addAll", "put", "putAll", "set", "remove", "clear").contains(action)) {
            return;
        }

        if (source.matches("java[.]util[.](List|Map|Set)[.](of|ofEntries|copyOf)|java[.]util[.]Collections[.](empty|singleton|unmodifiable).*|java[.]util[.]stream[.]Stream[.]toList")) {
            ctx.reportSingle("immutable-mutation", call, "Copy this unmodifiable collection before mutating it.");
        }
    }

    private boolean missingCleanup(Element target) {
        return !cleaned.contains(target) && !followedByCleanup(target, "remove");
    }

    private void checkLock(MethodInvocationTree call, Element target) {
        if (followedByCleanup(target, "unlock")) {
            return;
        }

        ctx.reportSingle("lock-cleanup", call, "Check acquisition followed by try and unlock in finally on the same lock.");
    }

    private boolean followedByCleanup(Element target, String action) {
        TreePath statement = getCurrentPath().getParentPath();
        if (!(statement.getParentPath().getLeaf() instanceof BlockTree block)) {
            return false;
        }

        int next = block.getStatements().indexOf(statement.getLeaf()) + 1;
        if (next <= 0 || next >= block.getStatements().size() || !(block.getStatements().get(next) instanceof TryTree attempt)) {
            return false;
        }

        TreePath path = new TreePath(statement.getParentPath(), attempt);
        return cleanup(path, attempt, action).contains(target);
    }

    private Set<Element> cleanup(TreePath path, TryTree attempt, String action) {
        Set<Element> result = new HashSet<>();
        if (attempt.getFinallyBlock() == null) {
            return result;
        }

        TreePath block = new TreePath(path, attempt.getFinallyBlock());
        for (Tree statement : attempt.getFinallyBlock().getStatements()) {
            if (!(statement instanceof ExpressionStatementTree expression)) {
                continue;
            }

            if (!(expression.getExpression() instanceof MethodInvocationTree call) || !call.getArguments().isEmpty()) {
                continue;
            }

            if (call.getMethodSelect() instanceof MemberSelectTree select && select.getIdentifier().contentEquals(action)) {
                TreePath receiver = TreePath.getPath(new TreePath(block, statement), select.getExpression());
                result.add(trees.getElement(receiver));
            }
        }

        return result;
    }

    @Override
    public Void visitTry(TryTree attempt, Void unused) {
        Set<Element> outer = cleaned;
        cleaned = new HashSet<>(outer);
        cleaned.addAll(cleanup(getCurrentPath(), attempt, "remove"));
        scan(attempt.getResources(), unused);
        scan(attempt.getBlock(), unused);
        scan(attempt.getCatches(), unused);
        cleaned = outer;
        return scan(attempt.getFinallyBlock(), unused);
    }

    @Override
    public Void scan(Tree tree, Void unused) {
        if (!(tree instanceof LambdaExpressionTree || tree instanceof ClassTree)) {
            return super.scan(tree, unused);
        }

        Set<Element> outer = cleaned;
        cleaned = new HashSet<>();
        super.scan(tree, unused);
        cleaned = outer;
        return null;
    }
}
