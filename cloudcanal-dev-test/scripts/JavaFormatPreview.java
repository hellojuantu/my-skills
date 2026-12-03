import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.Map;

import javax.xml.parsers.DocumentBuilderFactory;

import org.eclipse.jdt.core.JavaCore;
import org.eclipse.jdt.core.formatter.CodeFormatter;
import org.eclipse.jdt.internal.formatter.DefaultCodeFormatter;
import org.eclipse.jface.text.Document;
import org.w3c.dom.Element;

class JavaFormatPreview {
    public static void main(String[] args) throws Exception {
        var builder = DocumentBuilderFactory.newInstance();
        builder.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
        var profiles = builder.newDocumentBuilder().parse(args[0]).getElementsByTagName("profile");
        Map<String, String> options = new HashMap<>();
        for (int i = 0; i < profiles.getLength(); i++) {
            Element profile = (Element) profiles.item(i);
            if ("canal-format".equals(profile.getAttribute("name"))) {
                var settings = profile.getElementsByTagName("setting");
                for (int j = 0; j < settings.getLength(); j++) {
                    Element setting = (Element) settings.item(j);
                    options.put(setting.getAttribute("id"), setting.getAttribute("value"));
                }
                break;
            }
        }
        if (options.isEmpty()) {
            throw new IllegalArgumentException("The profile has no canal-format settings");
        }
        JavaCore.setComplianceOptions(JavaCore.VERSION_17, options);
        var formatter = new DefaultCodeFormatter(options);
        Path output = Path.of(args[1]);
        for (int i = 2; i < args.length; i++) {
            Path path = Path.of(args[i]);
            String source = Files.readString(path);
            var edit = formatter.format(CodeFormatter.K_COMPILATION_UNIT | CodeFormatter.F_INCLUDE_COMMENTS,
                source, 0, source.length(), 0, "\n");
            if (edit == null) {
                throw new IllegalArgumentException("Cannot format " + path);
            }
            var document = new Document(source);
            edit.apply(document);
            Files.writeString(output.resolve(i - 2 + ".java"), document.get());
        }
    }
}
