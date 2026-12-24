import java.io.IOException;
import java.nio.file.Path;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import com.sun.source.tree.AnnotationTree;
import com.sun.source.tree.ClassTree;
import com.sun.source.tree.CompilationUnitTree;
import com.sun.source.tree.MethodTree;
import com.sun.source.tree.ModifiersTree;
import com.sun.source.tree.ParameterizedTypeTree;
import com.sun.source.tree.Tree;
import com.sun.source.util.SourcePositions;

public class LayoutContext {

    private static final Pattern FINAL_MODIFIER = Pattern.compile("\\bfinal\\b");

    private final CompilationUnitTree unit;

    private final SourcePositions     positions;

    private final String              sourceFile;

    private final String              source;

    private final String              packageName;

    private final boolean             pay;

    private final boolean             businessSql;

    private final boolean             teamProject;

    private final boolean             cloudCanalWorker;

    private final boolean             importsSneakyThrows;

    private final boolean             springCollectionUtils;

    public LayoutContext(CompilationUnitTree unit, SourcePositions positions) throws IOException {
        this.unit = unit;
        this.positions = positions;
        this.sourceFile = Path.of(unit.getSourceFile().toUri()).getFileName().toString();
        this.source = unit.getSourceFile().getCharContent(true).toString();
        this.packageName = unit.getPackageName() == null ? "" : unit.getPackageName().toString();
        this.pay = packageName.startsWith("com.clougence.pay.");
        this.businessSql = isBusinessSql(unit, pay);
        this.teamProject = packageName.startsWith("com.clougence.") || packageName.startsWith("ai.reakh.");
        this.cloudCanalWorker = packageName.startsWith("com.clougence.cloudcanal.") && (packageName + ".").contains(".worker.");
        this.importsSneakyThrows = hasImport(unit, "lombok.SneakyThrows") || hasImport(unit, "lombok.*");
        this.springCollectionUtils = hasImport(unit, "org.springframework.util.CollectionUtils");
    }

    private static boolean isBusinessSql(CompilationUnitTree unit, boolean pay) {
        if (pay) {
            return true;
        }

        if (importsMyBatis(unit)) {
            return true;
        }

        return unit.getTypeDecls().stream().anyMatch(t -> t instanceof ClassTree c && c.getSimpleName().toString().endsWith("Mapper"));
    }

    public boolean isFlywayMigration(ClassTree type) {
        String base = String.valueOf(type.getExtendsClause());
        String flyway = "org.flywaydb.core.api.migration.BaseJavaMigration";
        if (!base.equals("BaseJavaMigration")) {
            return base.equals(flyway);
        }

        return hasImport(unit, flyway) || hasImport(unit, "org.flywaydb.core.api.migration.*");
    }

    public boolean isMyBatisMapper(ClassTree type) {
        if (type.getKind() != Tree.Kind.INTERFACE) {
            return false;
        }

        boolean mapStruct = hasImport(unit, "org.mapstruct.Mapper") || hasImport(unit, "org.mapstruct.*");
        for (AnnotationTree annotation : type.getModifiers().getAnnotations()) {
            String name = annotation.getAnnotationType().toString();
            if (name.equals("org.mapstruct.Mapper") || (name.equals("Mapper") && mapStruct)) {
                return false;
            }

            if (name.equals("Mapper") || name.equals("org.apache.ibatis.annotations.Mapper")) {
                return true;
            }
        }

        String plus = "com.baomidou.mybatisplus.core.mapper.";
        boolean importedBase = hasImport(unit, plus + "BaseMapper") || hasImport(unit, plus + "*");
        for (Tree base : type.getImplementsClause()) {
            Tree rawType = base instanceof ParameterizedTypeTree generic ? generic.getType() : base;
            String raw = rawType.toString();
            if (raw.equals(plus + "BaseMapper") || (importedBase && raw.equals("BaseMapper"))) {
                return true;
            }
        }

        String name = type.getSimpleName().toString();
        boolean mapperPackage = (packageName + ".").contains(".mapper.");
        return name.endsWith("Mapper") && (mapperPackage || importsMyBatis(unit));
    }

    private static boolean importsMyBatis(CompilationUnitTree unit) {
        return unit.getImports().stream().anyMatch(i -> i.getQualifiedIdentifier().toString().startsWith("org.apache.ibatis."));
    }

    private static boolean hasImport(CompilationUnitTree unit, String qualified) {
        return unit.getImports().stream().anyMatch(tree -> tree.getQualifiedIdentifier().toString().equals(qualified));
    }

    public CompilationUnitTree getUnit() {
        return unit;
    }

    public SourcePositions getPositions() {
        return positions;
    }

    public String getSourceFile() {
        return sourceFile;
    }

    public String getSource() {
        return source;
    }

    public boolean isPay() {
        return pay;
    }

    public boolean isBusinessSql() {
        return businessSql;
    }

    public boolean isTeamProject() {
        return teamProject;
    }

    public boolean isCloudCanalWorker() {
        return cloudCanalWorker;
    }

    public boolean isImportsSneakyThrows() {
        return importsSneakyThrows;
    }

    public boolean isSpringCollectionUtils() {
        return springCollectionUtils;
    }

    public long line(long position) {
        return unit.getLineMap().getLineNumber(position);
    }

    public long start(Tree tree) {
        return positions.getStartPosition(unit, tree);
    }

    public long end(Tree tree) {
        return positions.getEndPosition(unit, tree);
    }

    public void reportStart(String rule, Tree tree, String detail) {
        long first = start(tree);
        reportRange(rule, first, first + 1, detail);
    }

    public void reportSingle(String rule, Tree tree, String detail) {
        reportSpan(rule, tree, tree, detail);
    }

    public void reportSpan(String rule, Tree startTree, Tree endTree, String detail) {
        reportRange(rule, start(startTree), end(endTree), detail);
    }

    public void reportRange(String rule, long startPos, long endPos, String detail) {
        if (startPos >= 0 && endPos > startPos) {
            String suffix = detail == null ? "" : ":" + detail;
            System.out.println(sourceFile + ":" + rule + ":" + line(startPos) + ":" + line(endPos - 1) + suffix);
        }
    }

    public void reportPair(String rule, Tree previous, Tree current, String detail) {
        long leftStart = start(previous);
        long leftEnd = end(previous);
        long rightStart = start(current);
        long rightEnd = end(current);
        if (leftStart >= 0 && leftStart < rightStart && leftEnd > leftStart && rightEnd > rightStart) {
            String suffix = detail == null ? "" : ":" + detail;
            System.out.println(sourceFile + ":" + rule + ":" + line(leftStart) + ":" + line(leftEnd - 1) + ":" + line(rightStart) + ":" + line(rightEnd - 1) + suffix);
        }
    }

    public void reportFinalKeyword(ClassTree tree) {
        long startPos = start(tree.getModifiers());
        long endPos = end(tree.getModifiers());
        if (startPos < 0 || endPos <= startPos) {
            return;
        }

        Matcher keyword = FINAL_MODIFIER.matcher(source.substring((int) startPos, (int) endPos));
        if (keyword.find()) {
            long lineNumber = line(startPos + keyword.start());
            System.out.println(sourceFile + ":final-class:" + lineNumber + ":" + lineNumber + ":Remove final from this top-level class. New classes stay non-final.");
        }
    }

    public void reportDeclarationLine(ClassTree tree, String rule, String message) {
        long startPos = Math.max(start(tree), end(tree.getModifiers()));
        String pattern = "(?:\\b(?:class|interface|enum|record)|@interface)\\s+" + Pattern.quote(tree.getSimpleName().toString()) + "\\b";
        Matcher declaration = Pattern.compile(pattern).matcher(source);
        if (startPos >= 0 && declaration.find((int) startPos)) {
            long lineNumber = line(declaration.start());
            System.out.println(sourceFile + ":" + rule + ":" + lineNumber + ":" + lineNumber + ":" + message);
        }
    }

    public void rejectResolveName(String kind, CharSequence name, Tree tree) {
        String text = name == null ? "" : name.toString();
        if (!text.regionMatches(true, 0, "resolve", 0, "resolve".length())) {
            return;
        }

        String suggestion = nameReplacement(kind, text);
        String detail = "Do not start this " + kind + " name '" + name + "' with \"resolve\". ";
        detail += suggestion == null ? "Name what it is, not the lookup." : "Name the result, for example " + suggestion + ".";
        reportSingle("resolve-name", tree, detail);
    }

    public static boolean annotated(ModifiersTree modifiers, Set<String> names) {
        for (AnnotationTree annotation : modifiers.getAnnotations()) {
            String name = annotation.getAnnotationType().toString();
            if (names.contains(name.substring(name.lastIndexOf('.') + 1))) {
                return true;
            }
        }

        return false;
    }

    public static boolean isOverride(MethodTree method) {
        for (AnnotationTree annotation : method.getModifiers().getAnnotations()) {
            String name = annotation.getAnnotationType().toString();
            if ("Override".equals(name) || "java.lang.Override".equals(name)) {
                return true;
            }
        }

        return false;
    }

    private static String nameReplacement(String kind, String name) {
        int index = "resolve".length();
        if (index < name.length() && name.charAt(index) == '_') {
            index++;
        }

        if (index >= name.length() || !Character.isLetter(name.charAt(index))) {
            return null;
        }

        boolean word = Character.isUpperCase(name.charAt(index)) || index > "resolve".length();
        if (!word) {
            return null;
        }

        String rest = name.substring(index);
        boolean acronym = rest.length() > 1 && rest.chars().skip(1).allMatch(Character::isUpperCase);
        if ("class".equals(kind)) {
            return acronym ? rest.toUpperCase(Locale.ROOT) : Character.toUpperCase(rest.charAt(0)) + rest.substring(1);
        }

        return acronym ? rest.toLowerCase(Locale.ROOT) : Character.toLowerCase(rest.charAt(0)) + rest.substring(1);
    }
}
