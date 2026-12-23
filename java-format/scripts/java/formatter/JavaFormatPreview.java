import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

import javax.xml.parsers.DocumentBuilderFactory;

import org.eclipse.jdt.core.JavaCore;
import org.eclipse.jdt.core.dom.AST;
import org.eclipse.jdt.core.dom.ASTNode;
import org.eclipse.jdt.core.dom.ASTParser;
import org.eclipse.jdt.core.dom.ASTVisitor;
import org.eclipse.jdt.core.dom.ClassInstanceCreation;
import org.eclipse.jdt.core.dom.MethodInvocation;
import org.eclipse.jdt.core.dom.ParenthesizedExpression;
import org.eclipse.jdt.core.dom.SuperMethodInvocation;
import org.eclipse.jdt.core.formatter.CodeFormatter;
import org.eclipse.jdt.internal.formatter.DefaultCodeFormatter;
import org.eclipse.jface.text.Document;
import org.eclipse.text.edits.TextEdit;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

public class JavaFormatPreview {

    public static void main(String[] args) throws Exception {
        boolean preserveCalls = args[0].equals("--preserve-calls");
        int argIndex = preserveCalls ? 1 : 0;
        String profileName = "canal-format";
        if ("--profile".equals(args[argIndex])) {
            profileName = args[argIndex + 1];
            argIndex += 2;
        }

        DocumentBuilderFactory builder = DocumentBuilderFactory.newInstance();
        builder.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
        NodeList profiles = builder.newDocumentBuilder().parse(args[argIndex]).getElementsByTagName("profile");
        Map<String, String> options = loadProfileOptions(profiles, profileName);
        if (options.isEmpty()) {
            throw new IllegalArgumentException("The profile '" + profileName + "' has no formatter settings");
        }

        JavaCore.setComplianceOptions(JavaCore.VERSION_17, options);
        DefaultCodeFormatter formatter = new DefaultCodeFormatter(options);
        Path output = Path.of(args[argIndex + 1]);
        for (int i = argIndex + 2; i < args.length; i++) {
            Path path = Path.of(args[i]);
            String source = Files.readString(path);
            String separator = source.contains("\r\n") ? "\r\n" : "\n";
            String preview = format(formatter, source, separator, path);
            boolean checkCalls = preserveCalls && !source.equals(preview);
            String marked = checkCalls ? preserveArgumentLines(source, preview, separator, options) : source;
            if (!source.equals(marked)) {
                preview = formatMarked(formatter, marked, separator, path);
            }

            Files.writeString(output.resolve(i - (argIndex + 2) + ".java"), preview);
        }
    }

    private static String formatMarked(DefaultCodeFormatter formatter, String marked, String separator, Path path) throws Exception {
        String preview = format(formatter, marked, separator, path);
        if (!preview.equals(format(formatter, preview, separator, path))) {
            throw new IllegalArgumentException("Unstable argument layout after adding // in " + path);
        }

        return preview;
    }

    private static String format(DefaultCodeFormatter formatter, String source, String separator, Path path) throws Exception {
        int kind = CodeFormatter.K_COMPILATION_UNIT | CodeFormatter.F_INCLUDE_COMMENTS;
        TextEdit edit = formatter.format(kind, source, 0, source.length(), 0, separator);
        if (edit == null) {
            throw new IllegalArgumentException("Cannot format " + path);
        }

        Document document = new Document(source);
        edit.apply(document);
        return document.get();
    }

    // Each boundary spans the punctuation and whitespace between two syntax nodes.
    private record Boundary(int from, int to, String delimiter) {
        private boolean split(String text) {
            return text.substring(from, to).contains("\n");
        }
    }

    private static List<List<Boundary>> calls(String source, Map<String, String> options) {
        ASTParser parser = ASTParser.newParser(AST.getJLSLatest());
        parser.setCompilerOptions(options);
        parser.setSource(source.toCharArray());
        List<List<Boundary>> calls = new ArrayList<>();
        ASTNode root = parser.createAST(null);
        root.accept(new ASTVisitor() {
            @Override
            public boolean visit(MethodInvocation call) {
                collect(call.getName(), call.arguments());
                return true;
            }

            @Override
            public boolean visit(ClassInstanceCreation creation) {
                collect(creation.getType(), creation.arguments());
                return true;
            }

            @Override
            public boolean visit(SuperMethodInvocation call) {
                collect(call.getName(), call.arguments());
                return true;
            }

            private void collect(ASTNode target, List<?> arguments) {
                if (arguments.size() < 2) {
                    return;
                }

                List<Boundary> boundaries = new ArrayList<>();
                int end = target.getStartPosition() + target.getLength();
                boolean safe = true;
                for (Object item : arguments) {
                    ASTNode argument = (ASTNode) item;
                    safe &= canMark(argument, source);
                    boundaries.add(new Boundary(end, argument.getStartPosition(), boundaries.isEmpty() ? "(" : ","));
                    end = argument.getStartPosition() + argument.getLength();
                }

                int close = source.indexOf(')', end);
                if (close >= end) {
                    boundaries.add(new Boundary(end, close, ""));
                    calls.add(safe ? boundaries : List.of());
                }
            }
        });

        return calls;
    }

    private static boolean canMark(ASTNode argument, String source) {
        int start = argument.getStartPosition();
        boolean nestedCall = argument instanceof MethodInvocation || argument instanceof ClassInstanceCreation;
        int newline = source.indexOf('\n', start);
        if (!nestedCall && newline >= 0 && newline < start + argument.getLength()) {
            return false;
        }

        if (argument instanceof ClassInstanceCreation creation && creation.getAnonymousClassDeclaration() != null) {
            return false;
        }

        while (argument instanceof ParenthesizedExpression expression) {
            argument = expression.getExpression();
        }

        if (!(argument instanceof MethodInvocation call) || call.getExpression() == null) {
            return true;
        }

        String method = call.getName().getIdentifier();
        if (!method.equals("equals")) {
            return true;
        }

        String receiver = call.getExpression().toString();
        return !receiver.equals("Boolean.TRUE") && !receiver.equals("Boolean.FALSE");
    }

    private static String preserveArgumentLines(String source, String preview, String separator, Map<String, String> options) {
        List<List<Boundary>> before = calls(source, options);
        List<List<Boundary>> after = calls(preview, options);
        if (before.size() != after.size()) {
            return source;
        }

        // Formatting preserves AST traversal order. Apply edits backwards so nested offsets stay valid.
        Map<Integer, Boundary> edits = new TreeMap<>(Comparator.reverseOrder());
        for (int i = 0; i < before.size(); i++) {
            List<Boundary> original = before.get(i);
            List<Boundary> formatted = after.get(i);
            if (original.isEmpty() || formatted.isEmpty()) {
                continue;
            }

            if (original.size() != formatted.size()) {
                return source;
            }
            // Parents are visited first. A marked parent needs markers on a multiline argument call too.

            int end = original.get(original.size() - 1).to() + 1;
            boolean nested = edits.containsKey(end) && formatted.stream().anyMatch(gap -> gap.split(preview));
            if (requiresMarkers(original, formatted, source, preview, nested)) {
                original.forEach(gap -> edits.put(gap.from(), gap));
            }
        }

        StringBuilder result = new StringBuilder(source);
        for (Boundary gap : edits.values()) {
            result.replace(gap.from(), gap.to(), gap.delimiter() + " //" + separator);
        }

        return result.toString();
    }

    private static boolean requiresMarkers(List<Boundary> original, List<Boundary> formatted, String source, String preview, boolean nested) {
        boolean joined = false;
        for (int j = 0; j < original.size(); j++) {
            Boundary gap = original.get(j);
            String between = source.substring(gap.from(), gap.to()).strip();
            if (!between.equals(gap.delimiter())) {
                return false;
            }

            if (!nested && gap.delimiter().equals(",") && !gap.split(source)) {
                return false;
            }

            joined |= gap.split(source) && !formatted.get(j).split(preview);
        }

        return nested || joined;
    }

    private static Map<String, String> loadProfileOptions(NodeList profiles, String profileName) {
        Element matched = null;
        for (int i = 0; i < profiles.getLength(); i++) {
            Element profile = (Element) profiles.item(i);
            if (profileName.equals(profile.getAttribute("name"))) {
                matched = profile;
                break;
            }
        }

        if (matched == null && profiles.getLength() == 1) {
            matched = (Element) profiles.item(0);
        }

        Map<String, String> options = new HashMap<>();
        if (matched == null) {
            return options;
        }

        NodeList settings = matched.getElementsByTagName("setting");
        for (int j = 0; j < settings.getLength(); j++) {
            Element setting = (Element) settings.item(j);
            options.put(setting.getAttribute("id"), setting.getAttribute("value"));
        }

        return options;
    }
}
