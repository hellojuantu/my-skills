import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.Map;

import javax.xml.parsers.DocumentBuilderFactory;

import org.eclipse.jdt.core.JavaCore;
import org.eclipse.jdt.core.formatter.CodeFormatter;
import org.eclipse.jdt.internal.formatter.DefaultCodeFormatter;
import org.eclipse.jface.text.Document;
import org.eclipse.text.edits.TextEdit;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

class JavaFormatPreview {

    public static void main(String[] args) throws Exception {
        int argIndex = 0;
        String profileName = "canal-format";
        if (args.length >= 2 && "--profile".equals(args[0])) {
            profileName = args[1];
            argIndex = 2;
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
            TextEdit edit = formatter.format(CodeFormatter.K_COMPILATION_UNIT | CodeFormatter.F_INCLUDE_COMMENTS,
                source, 0, source.length(), 0, separator);
            if (edit == null) {
                throw new IllegalArgumentException("Cannot format " + path);
            }

            Document document = new Document(source);
            edit.apply(document);
            Files.writeString(output.resolve(i - (argIndex + 2) + ".java"), document.get());
        }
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
