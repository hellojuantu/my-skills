import java.util.HashSet;
import java.util.Set;
import java.util.regex.Pattern;

import javax.lang.model.element.Modifier;

import com.sun.source.tree.AnnotationTree;
import com.sun.source.tree.ClassTree;
import com.sun.source.tree.CompilationUnitTree;
import com.sun.source.tree.ExpressionStatementTree;
import com.sun.source.tree.IdentifierTree;
import com.sun.source.tree.ImportTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.MethodTree;
import com.sun.source.tree.Tree;
import com.sun.source.tree.VariableTree;
import com.sun.source.util.TreePathScanner;
import com.sun.source.util.Trees;

public class DeclarationRules extends TreePathScanner<Void, Void> {

    private static final Pattern MODEL = Pattern.compile(".+(?:DO|PO|DTO|VO|BO|Entity)");

    private static final Pattern CONSTANT = Pattern.compile("[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*");

    private static final Set<String> TESTS = Set.of("Test", "ParameterizedTest", "RepeatedTest", "TestFactory", "TestTemplate");

    private static final Set<String> LIFECYCLE = Set.of("BeforeEach", "AfterEach", "BeforeAll", "AfterAll", "Before", "After", "BeforeClass", "AfterClass");

    private final LayoutContext ctx;

    private final Trees trees;

    public DeclarationRules(LayoutContext ctx, Trees trees) {
        this.trees = trees;
        this.ctx = ctx;
    }

    @Override
    public Void visitCompilationUnit(CompilationUnitTree unit, Void unused) {
        if (unit.getPackageName() != null) {
            String name = unit.getPackageName().toString();
            if (!name.matches("[a-z][a-z0-9]*(?:\\.[a-z][a-z0-9]*)*")) {
                ctx.reportSingle("package-name", unit.getPackageName(), "Use lowercase package segments.");
            }
        }

        return super.visitCompilationUnit(unit, unused);
    }

    @Override
    public Void visitImport(ImportTree tree, Void unused) {
        String name = tree.getQualifiedIdentifier().toString();
        if (name.startsWith("org.apache.log4j.") || name.startsWith("org.apache.logging.log4j.") || name.startsWith("ch.qos.logback.")) {
            ctx.reportSingle("logging-facade", tree, "Use the application logging facade unless this module configures the backend.");
        }

        if (name.equals("org.apache.commons.beanutils.BeanUtils") || name.startsWith("org.apache.commons.beanutils.BeanUtils.")) {
            ctx.reportSingle("bean-copy", tree, "Review reflective property copying and prefer a typed mapper.");
        }

        return super.visitImport(tree, unused);
    }

    private void checkName(Tree declaration, String name) {
        if (name.isEmpty() || name.equals("<init>") || name.equals("_")) {
            return;
        }

        if (name.matches("[_$].*|.*[_$]") || name.matches(".*\\p{IsHan}.*")) {
            ctx.reportStart("identifier-name", declaration, "Avoid leading or trailing _ or $ and Chinese characters in identifiers.");
        } else if (declaration instanceof ClassTree type) {
            if (!ctx.isFlywayMigration(type) && !name.matches("[A-Z][a-zA-Z0-9]*")) {
                ctx.reportStart("type-name", declaration, "Use UpperCamelCase for type names.");
            }
        } else if (!name.matches("[a-z][a-zA-Z0-9]*")) {
            ctx.reportStart("member-name", declaration, "Use lowerCamelCase for methods, fields, parameters and locals.");
        }
    }

    @Override
    public Void visitClass(ClassTree tree, Void unused) {
        String name = tree.getSimpleName().toString();
        checkName(tree, name);
        checkOverloads(tree);
        if (LayoutContext.annotated(tree.getModifiers(), Set.of("FixMethodOrder", "TestMethodOrder"))) {
            ctx.reportStart("test-order", tree, "Check that each test passes independently of execution order.");
        }

        boolean abstractClass = tree.getKind() == Tree.Kind.CLASS && tree.getModifiers().getFlags().contains(Modifier.ABSTRACT);
        if (abstractClass && !name.startsWith("Abstract") && !name.startsWith("Base")) {
            ctx.reportStart("abstract-name", tree, "Prefix abstract classes with Abstract or Base.");
        }

        Tree parent = tree.getExtendsClause();
        boolean exception = parent != null && parent.toString().endsWith("Exception");
        if (exception && !name.isEmpty() && !name.endsWith("Exception")) {
            ctx.reportStart("exception-name", tree, "Use the Exception suffix for exception classes.");
        }

        return super.visitClass(tree, unused);
    }

    private void checkOverloads(ClassTree owner) {
        Set<String> seen = new HashSet<>();
        String previous = "";
        for (Tree member : owner.getMembers()) {
            if (!(member instanceof MethodTree method)) {
                continue;
            }

            String name = method.getName().toString();
            if (!name.equals(previous) && !seen.add(name)) {
                ctx.reportStart("overload-order", method, "Keep overloaded methods or constructors together.");
            }

            previous = name;
        }
    }

    public static boolean isTest(MethodTree method) {
        return LayoutContext.annotated(method.getModifiers(), TESTS);
    }

    private static boolean requiresContract(Tree owner, Set<Modifier> flags) {
        if (owner.getKind() != Tree.Kind.INTERFACE) {
            return flags.contains(Modifier.ABSTRACT);
        }

        ClassTree type = (ClassTree) owner;
        String name = type.getSimpleName().toString();
        return !name.endsWith("Mapper") && !LayoutContext.annotated(type.getModifiers(), Set.of("Mapper"));
    }

    @Override
    public Void visitMethod(MethodTree method, Void unused) {
        boolean test = isTest(method);
        if (test) {
            ctx.reportStart("test-location", method, "Keep tests under the test source root.");
        } else if (!LayoutContext.annotated(method.getModifiers(), Set.of("Override"))) {
            checkName(method, method.getName().toString());
        }

        Tree owner = getCurrentPath().getParentPath().getLeaf();
        Set<Modifier> flags = method.getModifiers().getFlags();
        if (owner instanceof ClassTree type) {
            checkAccess(type, method, flags);
        }

        if (method.getBody() == null && requiresContract(owner, flags) && trees.getDocComment(getCurrentPath()) == null) {
            ctx.reportStart("abstract-contract", method, "Document the caller and implementation contract with Javadoc.");
        }

        if (method.getBody() != null && !ctx.isPay()) {
            long length = ctx.line(ctx.end(method) - 1) - ctx.line(ctx.start(method)) + 1;
            if (length > 80) {
                ctx.reportSingle("method-length", method, "Method spans " + length + " lines. Look for a separate responsibility.");
            }
        }

        return super.visitMethod(method, unused);
    }

    private void checkAccess(ClassTree owner, MethodTree method, Set<Modifier> flags) {
        if (owner.getKind() == Tree.Kind.ANNOTATION_TYPE) {
            return;
        }

        if (owner.getKind() == Tree.Kind.INTERFACE) {
            if (flags.contains(Modifier.PUBLIC)) {
                ctx.reportSingle("interface-public", method.getModifiers(), "Omit redundant public on interface method '" + method.getName() + "'.");
            } else if (flags.contains(Modifier.ABSTRACT)) {
                ctx.reportStart("interface-modifier", method, "Omit redundant abstract on interface methods.");
            }

            return;
        }

        if (owner.getKind() == Tree.Kind.ENUM && method.getReturnType() == null) {
            if (flags.contains(Modifier.PRIVATE)) {
                ctx.reportSingle("enum-constructor-private", method.getModifiers(), "Omit redundant private on enum constructor '" + owner.getSimpleName() + "'.");
            }

            return;
        }

        if (flags.contains(Modifier.PUBLIC) || flags.contains(Modifier.PRIVATE) || flags.contains(Modifier.PROTECTED)) {
            return;
        }

        if (method.getReturnType() == null) {
            checkConstructorAccess(owner, method);
            return;
        }

        String message = "Declare public, protected or private on method '" + method.getName() + "'.";
        ctx.reportSingle("method-access", method.getReturnType(), message);
        if (!isTest(method) && !LayoutContext.annotated(method.getModifiers(), LIFECYCLE)) {
            ctx.reportSingle("test-helper-access", method.getReturnType(), message);
        }
    }

    private void checkConstructorAccess(ClassTree owner, MethodTree method) {
        if (method.getBody() == null || intentionalPackageAccess(method)) {
            return;
        }

        String access = "public, protected or private";
        if (owner.getKind() == Tree.Kind.RECORD && isCanonicalConstructor(method)) {
            Set<Modifier> flags = owner.getModifiers().getFlags();
            if (!flags.contains(Modifier.PUBLIC) && !flags.contains(Modifier.PROTECTED)) {
                return;
            }

            access = flags.contains(Modifier.PUBLIC) ? "public" : "public or protected";
        }

        long start = ctx.start(method);
        long end = ctx.start(method.getBody());
        if (start < 0 || end < start) {
            return;
        }

        String header = ctx.getSource().substring((int) start, (int) end);
        String name = owner.getSimpleName().toString();
        java.util.regex.Matcher declaration = Pattern.compile(Pattern.quote(name) + "\\s*(?:\\(|$)").matcher(header);
        long position = declaration.find() ? start + declaration.start() : start;
        ctx.reportRange("constructor-access", position, position + 1, "Declare " + access + " on constructor '" + name + "'.");
    }

    private static boolean isCanonicalConstructor(MethodTree method) {
        // Only non-canonical record constructors must delegate via this(...).
        for (Tree statement : method.getBody().getStatements()) {
            if (!(statement instanceof ExpressionStatementTree expression)
                || !(expression.getExpression() instanceof MethodInvocationTree call)) {
                continue;
            }

            if (call.getMethodSelect() instanceof IdentifierTree target && target.getName().contentEquals("this")) {
                return false;
            }
        }

        return true;
    }

    private static boolean intentionalPackageAccess(MethodTree method) {
        for (AnnotationTree annotation : method.getModifiers().getAnnotations()) {
            String name = annotation.getAnnotationType().toString();
            if (!name.equals("SuppressWarnings") && !name.equals("java.lang.SuppressWarnings")) {
                continue;
            }

            String arguments = annotation.getArguments().toString();
            if (arguments.contains("\"constructor-access\"")) {
                return true;
            }
        }

        return false;
    }

    @Override
    public Void visitVariable(VariableTree variable, Void unused) {
        Tree parent = getCurrentPath().getParentPath().getLeaf();
        String name = variable.getName().toString();
        if (parent instanceof ClassTree owner) {
            checkField(owner, variable, name);
        } else if (!name.equals("this")) {
            checkName(variable, name);
        }

        return super.visitVariable(variable, unused);
    }

    private void checkField(ClassTree owner, VariableTree field, String name) {
        Set<Modifier> flags = field.getModifiers().getFlags();
        boolean constant = flags.contains(Modifier.STATIC) && flags.contains(Modifier.FINAL);
        if (constant || owner.getKind() == Tree.Kind.INTERFACE) {
            boolean special = Set.of("serialVersionUID", "serialPersistentFields", "log", "logger").contains(name);
            boolean migrationSqlList = name.equals("sqls") && ctx.isFlywayMigration(owner)
                && Set.of("List<String>", "java.util.List<String>").contains(field.getType().toString());

            if (!CONSTANT.matcher(name).matches() && !special && !migrationSqlList) {
                ctx.reportStart("constant-name", field, "Use uppercase words separated by underscores for constants.");
            }

            return;
        }

        checkName(field, name);
        boolean model = MODEL.matcher(owner.getSimpleName()).matches();
        if (flags.contains(Modifier.STATIC) || !model) {
            return;
        }

        String type = field.getType().toString();
        boolean bool = Set.of("boolean", "Boolean", "java.lang.Boolean").contains(type);
        if (bool && name.matches("is[A-Z].*")) {
            ctx.reportStart("model-boolean-name", field, "Check serialized names and accessor bindings before removing the is prefix.");
        }

        if (field.getType().getKind() == Tree.Kind.PRIMITIVE_TYPE) {
            ctx.reportStart("model-primitive", field, "Check whether this model must distinguish a missing value from zero or false.");
        }

        if (field.getInitializer() != null) {
            ctx.reportStart("model-default", field, "Verify that a field default cannot overwrite an absent value during mapping.");
        }
    }
}
