import java.util.List;
import java.util.regex.Pattern;

import com.sun.source.tree.ImportTree;

public class ImportRules {

    private ImportRules() {
    }

    public static void check(LayoutContext ctx) {
        List<? extends ImportTree> imports = ctx.getUnit().getImports();
        if (imports.isEmpty()) {
            return;
        }

        int jakartaGroup = detectJakartaGroup(imports);
        String body = sourceAfterImports(ctx, imports);
        ImportTree previous = null;
        int prevGroup = -1;
        for (ImportTree imp : imports) {
            String qualified = imp.getQualifiedIdentifier().toString();
            long start = ctx.start(imp);
            long end = ctx.end(imp);
            if (start < 0 || end <= start) {
                continue;
            }

            long first = ctx.line(start);
            long last = ctx.line(end - 1);
            checkUnused(ctx, qualified, body, first, last);
            int group = importGroup(imp, jakartaGroup);
            if (previous != null) {
                checkOrderAndGap(ctx, previous, imp, qualified, prevGroup, group, first, last);
            }

            previous = imp;
            prevGroup = group;
        }
    }

    private static int detectJakartaGroup(List<? extends ImportTree> imports) {
        boolean seenOrgOrCom = false;
        for (ImportTree imp : imports) {
            if (imp.isStatic()) {
                continue;
            }

            String qualified = imp.getQualifiedIdentifier().toString();
            if (qualified.startsWith("org.") || qualified.startsWith("com.")) {
                seenOrgOrCom = true;
            } else if (qualified.startsWith("jakarta.") && seenOrgOrCom) {
                return 5;
            }
        }

        return 2;
    }

    private static String sourceAfterImports(LayoutContext ctx, List<? extends ImportTree> imports) {
        long lastImportEnd = 0;
        for (ImportTree imp : imports) {
            long end = ctx.end(imp);
            if (end > lastImportEnd) {
                lastImportEnd = end;
            }
        }

        String source = ctx.getSource();
        if (lastImportEnd > 0 && lastImportEnd <= source.length()) {
            return source.substring((int) lastImportEnd);
        }

        return source;
    }

    private static void checkUnused(LayoutContext ctx, String qualified, String body, long first, long last) {
        if (qualified.endsWith(".*")) {
            return;
        }

        int dot = qualified.lastIndexOf('.');
        String simpleName = dot >= 0 ? qualified.substring(dot + 1) : qualified;
        if (!simpleName.isEmpty() && !Pattern.compile("\\b" + Pattern.quote(simpleName) + "\\b").matcher(body).find()) {
            System.out.println(ctx.getSourceFile() + ":unused-import:" + first + ":" + last + ":" + qualified);
        }
    }

    private static void checkOrderAndGap(LayoutContext ctx, ImportTree previous, ImportTree current, String qualified, int prevGroup, int group, long first, long last) {
        if (group < prevGroup) {
            System.out.println(ctx.getSourceFile() + ":import-order:" + first + ":" + last + ":" + qualified);
            return;
        }

        if (group > prevGroup) {
            ctx.reportPair("import-gap", previous, current, null);
        }
    }

    private static int importGroup(ImportTree imp, int jakartaGroup) {
        if (imp.isStatic()) {
            return 0;
        }

        String qualified = imp.getQualifiedIdentifier().toString();
        if (qualified.startsWith("java.")) {
            return 1;
        }

        if (qualified.startsWith("javax.")) {
            return 2;
        }

        if (qualified.startsWith("jakarta.")) {
            return jakartaGroup;
        }

        if (qualified.startsWith("org.")) {
            return 3;
        }

        if (qualified.startsWith("com.")) {
            return 4;
        }

        return 5;
    }
}
