import java.util.HashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

import javax.lang.model.element.Modifier;

import com.sun.source.tree.AnnotationTree;
import com.sun.source.tree.AssignmentTree;
import com.sun.source.tree.BlockTree;
import com.sun.source.tree.ClassTree;
import com.sun.source.tree.CompoundAssignmentTree;
import com.sun.source.tree.ExpressionStatementTree;
import com.sun.source.tree.ExpressionTree;
import com.sun.source.tree.IdentifierTree;
import com.sun.source.tree.IfTree;
import com.sun.source.tree.LambdaExpressionTree;
import com.sun.source.tree.MemberSelectTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.MethodTree;
import com.sun.source.tree.NewClassTree;
import com.sun.source.tree.ReturnTree;
import com.sun.source.tree.StatementTree;
import com.sun.source.tree.ThrowTree;
import com.sun.source.tree.Tree;
import com.sun.source.tree.UnaryTree;
import com.sun.source.tree.VariableTree;
import com.sun.source.util.TreeScanner;

public class DesignAndBoundaryRules {

    private static final Pattern     JSON_TREE        = Pattern.compile("\\b(?:JsonNode|ObjectNode|ArrayNode)\\b");

    private static final Pattern     WEBHOOK_HINT     = Pattern.compile("(?i)webhook|callback|notify");

    private static final Pattern     REQUIRE_CALL     = Pattern.compile("^require(?:[A-Z]\\w*|d)?$");

    private static final Pattern     TEST_HOOK_TYPE   = Pattern.compile("^(?:(?:java\\.time\\.)?Clock|(?:java\\.util\\.function\\.)?(?:Long|Int|Double|Boolean)Supplier)$");

    private static final Set<String> SPRING_BEANS     = Set.of("Service", "Component", "Repository", "Controller", "RestController");

    private static final Set<String> MAPPING_ANNOTS   = Set.of("RequestMapping", "GetMapping", "PostMapping", "PutMapping", "DeleteMapping", "PatchMapping");

    private static final Set<String> DATA_MODEL_ANNOT = Set.of("Data", "Getter", "Setter", "Value", "Builder");

    private static final Set<String> SKIP_CTOR_ANNOT  = Set.of( //
        "Data", //
        "Setter", //
        "Value", //
        "NoArgsConstructor", //
        "AllArgsConstructor", //
        "RequiredArgsConstructor", //
        "Entity", //
        "Embeddable", //
        "ConfigurationProperties", //
        "TableName" //
    );

    private static final String      ACTION_MSG       = "Expose each action as its own mapping method with a typed @Valid FO instead of dispatching through /{action}.";

    private static final int         MAX_METHOD_LINES = 120;

    private static final int         MAX_BOOL_FLAGS   = 5;

    private static final int         MAX_REQUIRES     = 4;

    private DesignAndBoundaryRules() {
    }

    public static boolean jsonType(Tree type) {
        return type != null && JSON_TREE.matcher(type.toString()).find();
    }

    public static void checkClassModifiers(LayoutContext ctx, ClassTree tree) {
        boolean topLevel = ctx.getUnit().getTypeDecls().contains(tree);
        if (topLevel && tree.getKind() == Tree.Kind.CLASS && tree.getModifiers().getFlags().contains(Modifier.FINAL)) {
            ctx.reportFinalKeyword(tree);
        }

        if (topLevel && !tree.getModifiers().getFlags().contains(Modifier.PUBLIC)) {
            ctx.reportDeclarationLine(tree, "public-class", "Make this top-level class public and keep it in its own file.");
        }
    }

    public static void checkUnusedFields(LayoutContext ctx, ClassTree owner) {
        if (owner.getKind() != Tree.Kind.CLASS || LayoutContext.annotated(owner.getModifiers(), DATA_MODEL_ANNOT)
            || LayoutContext.annotated(owner.getModifiers(), SKIP_CTOR_ANNOT)) {
            return;
        }

        Map<String, VariableTree> candidates = new LinkedHashMap<>();
        for (Tree member : owner.getMembers()) {
            if (member instanceof VariableTree field && field.getModifiers().getFlags().contains(Modifier.PRIVATE)
                && field.getModifiers().getAnnotations().isEmpty() && !field.getName().contentEquals("serialVersionUID")) {
                candidates.put(field.getName().toString(), field);
            }
        }

        if (candidates.isEmpty()) {
            return;
        }

        new TreeScanner<Void, Void>() {

            @Override
            public Void visitIdentifier(IdentifierTree tree, Void unused) {
                candidates.remove(tree.getName().toString());
                return null;
            }

            @Override
            public Void visitMemberSelect(MemberSelectTree tree, Void unused) {
                candidates.remove(tree.getIdentifier().toString());
                return super.visitMemberSelect(tree, unused);
            }
        }.scan(ctx.getUnit(), null);

        candidates.forEach((name, field) -> ctx.reportSingle("unused-private-field", field, "No direct reference to private field '" + name + "'. Check framework use before removal."));
    }

    public static void checkMethodAccess(LayoutContext ctx, ClassTree owner, MethodTree method) {
        if (owner.getKind() == Tree.Kind.INTERFACE || owner.getKind() == Tree.Kind.ANNOTATION_TYPE) {
            return;
        }

        Set<Modifier> flags = method.getModifiers().getFlags();
        if (!flags.contains(Modifier.PUBLIC) && !flags.contains(Modifier.PRIVATE) && !flags.contains(Modifier.PROTECTED)) {
            ctx.reportSingle("method-access", method.getReturnType(), "Declare public, protected or private on method '" + method.getName() + "'.");
        }
    }

    public static void checkNestedModel(LayoutContext ctx, ClassTree owner, ClassTree nested) {
        if (isNestedModel(owner, nested)) {
            ctx.reportDeclarationLine(nested, "nested-model", "Move this data type to its own top-level model file.");
        }
    }

    public static void checkConstructor(LayoutContext ctx, ClassTree owner) {
        if (owner.getKind() != Tree.Kind.CLASS || LayoutContext.annotated(owner.getModifiers(), SKIP_CTOR_ANNOT)) {
            return;
        }

        MethodTree constructor = null;
        Map<String, VariableTree> fields = new LinkedHashMap<>();
        for (Tree member : owner.getMembers()) {
            if (member instanceof MethodTree method && method.getReturnType() == null) {
                if (constructor != null) {
                    return;
                }

                constructor = method;
            } else if (member instanceof VariableTree field && !field.getModifiers().getFlags().contains(Modifier.STATIC)) {
                fields.put(field.getName().toString(), field);
            }
        }

        if (constructor == null || constructor.getBody() == null || fields.isEmpty()) {
            return;
        }

        Map<String, Integer> writes = writeCounts(owner);
        List<? extends StatementTree> body = constructor.getBody().getStatements();
        List<? extends VariableTree> params = constructor.getParameters();
        boolean simple = isSimpleConstructorHeader(owner, constructor, fields.size());
        Iterator<String> names = fields.keySet().iterator();
        for (int i = 0; i < body.size(); i++) {
            if (!(body.get(i) instanceof ExpressionStatementTree statement) || !(statement.getExpression() instanceof AssignmentTree assignment)) {
                simple = false;
                continue;
            }

            String name = writtenName(assignment.getVariable());
            VariableTree field = fields.get(name);
            boolean explicit = assignment.getVariable().toString().equals("this." + name);
            if (field == null || (!explicit && (!(assignment.getVariable() instanceof IdentifierTree)
                || params.stream().anyMatch(param -> param.getName().contentEquals(name))))) {
                simple = false;
                continue;
            }

            Set<Modifier> flags = field.getModifiers().getFlags();
            boolean plain = field.getInitializer() == null && field.getModifiers().getAnnotations().isEmpty() && flags.contains(Modifier.PRIVATE);
            if (plain && !flags.contains(Modifier.FINAL) && !flags.contains(Modifier.VOLATILE) && writes.get(name) == 1) {
                ctx.reportSingle("field-final", field, name);
            }

            simple = simple && plain && flags.contains(Modifier.FINAL) && explicit && names.next().equals(name)
                && params.get(i).getName().contentEquals(name) && params.get(i).getModifiers().getAnnotations().isEmpty()
                && params.get(i).getType().toString().equals(field.getType().toString()) && CallAndExpressionRules.isVariable(assignment.getExpression(), name);
        }

        if (simple) {
            ctx.reportSingle("constructor-lombok", constructor, "Consider Lombok @RequiredArgsConstructor for this assignment-only constructor.");
        }
    }

    public static boolean checkEndpoint(LayoutContext ctx, MethodTree method) {
        AnnotationTree mapping = null;
        boolean webhook = WEBHOOK_HINT.matcher(method.getName()).find();
        for (AnnotationTree annotation : method.getModifiers().getAnnotations()) {
            String name = annotation.getAnnotationType().toString();
            String simple = name.substring(name.lastIndexOf('.') + 1);
            if (!MAPPING_ANNOTS.contains(simple)) {
                continue;
            }

            mapping = annotation;
            String text = annotation.toString();
            if (WEBHOOK_HINT.matcher(text).find()) {
                webhook = true;
            }

            if (ctx.isPay() && text.contains("{action}")) {
                ctx.reportSingle("action-dispatch-endpoint", annotation, ACTION_MSG);
            }
        }

        if (mapping == null) {
            return false;
        }

        if (jsonType(method.getReturnType())) {
            ctx.reportSingle("json-body", method.getReturnType(), "Return a typed response for a fixed JSON contract.");
        }

        boolean reportedAction = mapping.toString().contains("{action}");
        for (VariableTree parameter : method.getParameters()) {
            if (ctx.isPay() && !reportedAction && isActionPathVariable(parameter)) {
                ctx.reportSingle("action-dispatch-endpoint", parameter, ACTION_MSG);
                reportedAction = true;
            }

            if (!LayoutContext.annotated(parameter.getModifiers(), Set.of("RequestBody"))) {
                continue;
            }

            if (ctx.isPay() && parameter.getType().toString().endsWith("FO") && !LayoutContext.annotated(parameter.getModifiers(), Set.of("Valid", "Validated"))) {
                ctx.reportSingle("validate-fo", parameter, "Validate the request FO at the controller boundary with @Valid or @Validated.");
            }

            if (jsonType(parameter.getType())) {
                ctx.reportSingle("json-body", parameter, "Bind fixed request fields to a typed request model.");
            } else if (ctx.isPay() && !webhook && rawBodyType(parameter.getType())) {
                String message = "Bind fixed request JSON to a typed @Valid FO instead of @RequestBody " + parameter.getType()
                    + ". Keep raw bodies for webhook signature verification.";

                ctx.reportSingle("raw-request-body", parameter, message);
            }
        }

        return true;
    }

    public static void checkMethodDesign(LayoutContext ctx, ClassTree owner, MethodTree method, boolean endpoint) {
        if (method.getReturnType() == null) {
            checkBeanConstructor(ctx, owner, method);
            return;
        }

        if (!endpoint) {
            checkJsonTreeSignature(ctx, owner, method);
        }

        BlockTree body = method.getBody();
        if (body == null) {
            return;
        }

        boolean defaultMethod = method.getModifiers().getFlags().contains(Modifier.DEFAULT);
        boolean inInterface = owner != null && owner.getKind() == Tree.Kind.INTERFACE;
        if (defaultMethod && inInterface && emptyBody(body)) {
            ctx.reportSingle("empty-interface-default", method, "Empty default method '" + method.getName()
                + "'. Declare it without a body and implement it explicitly in each implementing class, or supply a shared implementation.");
        }

        if (!ctx.isPay()) {
            return;
        }

        checkPayMethodComplexity(ctx, method, body);
    }

    private static boolean emptyBody(BlockTree body) {
        return body.getStatements().stream().allMatch(statement -> statement.getKind() == Tree.Kind.EMPTY_STATEMENT
            || (statement instanceof ReturnTree ret && ret.getExpression() == null));
    }

    public static void checkMapperParameters(LayoutContext ctx, ClassTree owner, MethodTree method) {
        if (!ctx.isPay() || owner.getKind() != Tree.Kind.INTERFACE || !owner.getSimpleName().toString().endsWith("Mapper")
            || method.getBody() != null || method.getParameters().size() < 2 || LayoutContext.isOverride(method)) {
            return;
        }

        List<? extends VariableTree> parameters = method.getParameters().stream()
            .filter(p -> !p.getType().toString().matches("(?:.*\\.)?(?:RowBounds|ResultHandler)(?:<.*>)?")).toList();

        if (parameters.size() > 1) {
            for (VariableTree parameter : parameters) {
                if (!LayoutContext.annotated(parameter.getModifiers(), Set.of("Param"))) {
                    ctx.reportSingle("mapper-param", parameter, "Name mapper parameter '" + parameter.getName() + "' with @Param.");
                }
            }
        }
    }

    public static void checkField(LayoutContext ctx, ClassTree owner, VariableTree field) {
        if (ctx.isPay() && !LayoutContext.annotated(field.getModifiers(), Set.of("Qualifier", "Lazy", "Value"))) {
            for (AnnotationTree annotation : field.getModifiers().getAnnotations()) {
                String name = annotation.getAnnotationType().toString();
                if ((name.equals("Autowired") || name.endsWith(".Autowired")) && annotation.getArguments().isEmpty()) {
                    ctx.reportSingle("resource-field", annotation, "Use @Resource for ordinary Pay field injection.");
                }
            }
        }

        if (ctx.isPay() && field.getModifiers().getFlags().contains(Modifier.STATIC) && objectMapperType(field.getType())) {
            ctx.reportSingle("static-object-mapper", field, "Reuse the Spring ObjectMapper or PayJsons instead of creating a module-local static ObjectMapper.");
        }

        if (LayoutContext.annotated(owner.getModifiers(), SPRING_BEANS) && !field.getModifiers().getFlags().contains(Modifier.STATIC) && testHookType(field.getType())) {
            String message = "Do not inject test hook '" + field.getType() + "' into a Spring bean field. Use system time or pass values directly.";
            ctx.reportSingle("service-test-hook", field, message);
        }

        boolean dataModel = owner.getSimpleName().toString().matches(".+(?:DO|VO|FO|DTO)");
        if (!dataModel && jsonType(field.getType())) {
            ctx.reportSingle("json-tree-api", field, "Prefer a typed model over JSON tree types unless the keys are schema-dynamic.");
        }

        if (ctx.isTeamProject() && field.getName().contentEquals("log") && field.getModifiers().getFlags().containsAll(Set.of(Modifier.STATIC, Modifier.FINAL))
            && field.getInitializer() instanceof MethodInvocationTree call && call.getMethodSelect().toString().equals("LoggerFactory.getLogger")
            && call.getArguments().size() == 1 && call.getArguments().get(0).toString().equals(owner.getSimpleName() + ".class")) {
            ctx.reportSingle("logger-lombok", field, "Consider @Slf4j for this class logger.");
        }
    }

    private static boolean isNestedModel(ClassTree owner, ClassTree type) {
        boolean dataName = type.getSimpleName().toString().matches(".+(?:DO|VO|FO|DTO|Request|Response)");
        if (type.getKind() == Tree.Kind.RECORD) {
            return dataName || owner.getSimpleName().toString().matches(".+(?:Mapper|Dao|DAO|Client)");
        }

        if (type.getKind() != Tree.Kind.CLASS || type.getSimpleName().length() == 0) {
            return false;
        }

        boolean fields = type.getMembers().stream().anyMatch(m -> m instanceof VariableTree field && !field.getModifiers().getFlags().contains(Modifier.STATIC));
        if (!fields) {
            return false;
        }

        if (LayoutContext.annotated(type.getModifiers(), DATA_MODEL_ANNOT) || dataName) {
            return true;
        }

        return type.getMembers().stream().noneMatch(m -> m instanceof MethodTree method && method.getReturnType() != null);
    }

    private static boolean isSimpleConstructorHeader(ClassTree owner, MethodTree constructor, int fieldCount) {
        return constructor.getModifiers().getAnnotations().isEmpty() && constructor.getModifiers().getFlags().contains(Modifier.PUBLIC)
               && constructor.getBody().getStatements().size() == fieldCount && constructor.getParameters().size() == fieldCount
               && constructor.getThrows().isEmpty() && owner.getExtendsClause() == null;
    }

    private static boolean isActionPathVariable(VariableTree parameter) {
        if (!LayoutContext.annotated(parameter.getModifiers(), Set.of("PathVariable"))) {
            return false;
        }

        if (parameter.getName().contentEquals("action")) {
            return true;
        }

        return parameter.getModifiers().getAnnotations().stream().anyMatch(a -> a.toString().contains("\"action\""));
    }

    private static void checkBeanConstructor(LayoutContext ctx, ClassTree owner, MethodTree constructor) {
        if (owner == null || !LayoutContext.annotated(owner.getModifiers(), SPRING_BEANS)) {
            return;
        }

        for (VariableTree param : constructor.getParameters()) {
            if (testHookType(param.getType())) {
                String message = "Do not inject test hook '" + param.getType() + "' into a Spring bean constructor. Use system time or pass values directly.";
                ctx.reportSingle("service-test-hook", param, message);
            }
        }
    }

    private static void checkJsonTreeSignature(LayoutContext ctx, ClassTree owner, MethodTree method) {
        if (owner != null && owner.getSimpleName().toString().matches(".+(?:DO|VO|FO|DTO)")) {
            return;
        }

        Tree jsonMember = jsonType(method.getReturnType()) ? method.getReturnType() : null;
        if (jsonMember == null) {
            for (VariableTree param : method.getParameters()) {
                if (jsonType(param.getType())) {
                    jsonMember = param;
                    break;
                }
            }
        }

        if (jsonMember != null) {
            ctx.reportSingle("json-tree-api", jsonMember, "Prefer a typed model over JSON tree types unless the keys are schema-dynamic.");
        }
    }

    private static void checkPayMethodComplexity(LayoutContext ctx, MethodTree method, BlockTree body) {
        long bodyStart = ctx.start(body);
        long bodyEnd = ctx.end(body);
        if (bodyStart >= 0 && bodyEnd > bodyStart) {
            long lines = ctx.line(bodyEnd - 1) - ctx.line(bodyStart) + 1;
            if (lines > MAX_METHOD_LINES) {
                String message = "Method '" + method.getName() + "' is " + lines + " lines long (limit " + MAX_METHOD_LINES
                    + "). Split cohesive stages or distinct business flows into separate methods.";

                ctx.reportSpan("long-method", method, body, message);
            }
        }

        int boolFlags = countLocalBooleanFlags(body);
        if (boolFlags >= MAX_BOOL_FLAGS) {
            String message = "Method '" + method.getName() + "' declares " + boolFlags
                + " local boolean flags. Split distinct business flows into cohesive methods instead of multiplexing them with flags.";

            ctx.reportSpan("boolean-flag-overload", method, body, message);
        }

        int requires = countRequireCalls(body);
        if (requires >= MAX_REQUIRES || (requires >= 2 && hasInterleavedRequires(body))) {
            String message = "Method '" + method.getName() + "' scatters " + requires
                + " require* checks. Validate inputs once at the entry boundary and trust validated domain models inside.";

            ctx.reportSpan("scattered-guards", method, body, message);
        }
    }

    private static boolean rawBodyType(Tree type) {
        return type != null && Set.of("byte[]", "String", "java.lang.String").contains(type.toString().replace(" ", ""));
    }

    private static boolean objectMapperType(Tree type) {
        return type != null && Set.of("ObjectMapper", "com.fasterxml.jackson.databind.ObjectMapper").contains(type.toString());
    }

    private static boolean booleanType(Tree type) {
        return type != null && Set.of("boolean", "Boolean", "java.lang.Boolean").contains(type.toString());
    }

    private static boolean testHookType(Tree type) {
        return type != null && TEST_HOOK_TYPE.matcher(type.toString()).matches();
    }

    private static boolean isRequireCall(MethodInvocationTree call) {
        ExpressionTree select = call.getMethodSelect();
        if (select instanceof IdentifierTree id) {
            return REQUIRE_CALL.matcher(id.getName()).matches();
        }

        if (select instanceof MemberSelectTree member) {
            String owner = member.getExpression().toString();
            if ("Objects".equals(owner) || "java.util.Objects".equals(owner)) {
                return false;
            }

            return REQUIRE_CALL.matcher(member.getIdentifier()).matches();
        }

        return false;
    }

    private static int countRequireCalls(Tree tree) {
        int[] count = { 0 };
        new TreeScanner<Void, Void>() {

            @Override
            public Void visitClass(ClassTree nested, Void unused) {
                return null;
            }

            @Override
            public Void visitMethodInvocation(MethodInvocationTree invocation, Void unused) {
                if (isRequireCall(invocation)) {
                    count[0]++;
                }

                return super.visitMethodInvocation(invocation, unused);
            }
        }.scan(tree, null);

        return count[0];
    }

    private static int countLocalBooleanFlags(BlockTree body) {
        int[] count = { 0 };
        new TreeScanner<Void, Void>() {

            @Override
            public Void visitClass(ClassTree nested, Void unused) {
                return null;
            }

            @Override
            public Void visitLambdaExpression(LambdaExpressionTree lambda, Void unused) {
                return scan(lambda.getBody(), unused);
            }

            @Override
            public Void visitVariable(VariableTree variable, Void unused) {
                if (booleanType(variable.getType())) {
                    count[0]++;
                }

                return super.visitVariable(variable, unused);
            }
        }.scan(body, null);

        return count[0];
    }

    private static boolean isTopLevelGuardStatement(StatementTree statement) {
        if (statement instanceof ExpressionStatementTree expr && expr.getExpression() instanceof MethodInvocationTree call) {
            return isRequireCall(call);
        }

        if (!(statement instanceof IfTree branch) || branch.getElseStatement() != null) {
            return false;
        }

        Tree thenBody = branch.getThenStatement();
        if (thenBody instanceof ThrowTree || thenBody instanceof ReturnTree) {
            return true;
        }

        if (thenBody instanceof ExpressionStatementTree expr && expr.getExpression() instanceof MethodInvocationTree call) {
            return isRequireCall(call);
        }

        if (thenBody instanceof BlockTree block && !block.getStatements().isEmpty()) {
            List<? extends StatementTree> body = block.getStatements();
            Tree.Kind last = body.get(body.size() - 1).getKind();
            if (last == Tree.Kind.THROW || last == Tree.Kind.RETURN) {
                return true;
            }

            return body.stream().allMatch(s -> isTopLevelGuardStatement(s) || isPreambleVariable(s));
        }

        return false;
    }

    private static boolean isPreambleVariable(StatementTree statement) {
        if (!(statement instanceof VariableTree variable)) {
            return false;
        }

        ExpressionTree init = variable.getInitializer();
        if (init == null) {
            return true;
        }

        return !(init instanceof NewClassTree);
    }

    private static boolean hasInterleavedRequires(BlockTree body) {
        boolean sawRequire = false;
        boolean sawWorkAfterRequire = false;
        for (StatementTree statement : body.getStatements()) {
            int inStatement = countRequireCalls(statement);
            boolean pureGuard = isTopLevelGuardStatement(statement);
            boolean nonGuardWork = !pureGuard && !isPreambleVariable(statement);
            if (inStatement > 0) {
                if (sawWorkAfterRequire) {
                    return true;
                }

                sawRequire = true;
                if (nonGuardWork) {
                    sawWorkAfterRequire = true;
                }
            } else if (sawRequire && nonGuardWork) {
                sawWorkAfterRequire = true;
            }
        }

        return false;
    }

    private static String writtenName(ExpressionTree target) {
        if (target instanceof MemberSelectTree member) {
            return member.getIdentifier().toString();
        }

        return target.toString();
    }

    private static Map<String, Integer> writeCounts(ClassTree owner) {
        Map<String, Integer> writes = new HashMap<>();
        new TreeScanner<Void, Void>() {

            @Override
            public Void visitAssignment(AssignmentTree tree, Void unused) {
                writes.merge(writtenName(tree.getVariable()), 1, Integer::sum);
                return super.visitAssignment(tree, unused);
            }

            @Override
            public Void visitCompoundAssignment(CompoundAssignmentTree tree, Void unused) {
                writes.merge(writtenName(tree.getVariable()), 1, Integer::sum);
                return super.visitCompoundAssignment(tree, unused);
            }

            @Override
            public Void visitUnary(UnaryTree tree, Void unused) {
                switch (tree.getKind()) {
                    case PREFIX_INCREMENT, PREFIX_DECREMENT, POSTFIX_INCREMENT, POSTFIX_DECREMENT -> writes.merge(writtenName(tree.getExpression()), 1, Integer::sum);
                    default -> {
                    }
                }

                return super.visitUnary(tree, unused);
            }
        }.scan(owner, null);

        return writes;
    }
}
