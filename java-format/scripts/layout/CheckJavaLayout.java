import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;

import javax.tools.Diagnostic;
import javax.tools.DiagnosticCollector;
import javax.tools.JavaCompiler;
import javax.tools.JavaFileObject;
import javax.tools.StandardJavaFileManager;
import javax.tools.ToolProvider;

import com.sun.source.tree.CompilationUnitTree;
import com.sun.source.util.JavacTask;
import com.sun.source.util.SourcePositions;
import com.sun.source.util.Trees;

public class CheckJavaLayout {

    public static void main(String[] args) throws IOException {
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        DiagnosticCollector<JavaFileObject> diagnostics = new DiagnosticCollector<>();
        try (StandardJavaFileManager files = compiler.getStandardFileManager(diagnostics, null, StandardCharsets.UTF_8)) {
            JavacTask parser = (JavacTask) compiler.getTask( //
                null, //
                files, //
                diagnostics, //
                List.of("-proc:none"), //
                null, //
                files.getJavaFileObjectsFromStrings(Arrays.asList(args)) //
            );
            SourcePositions positions = Trees.instance(parser).getSourcePositions();
            for (CompilationUnitTree unit : parser.parse()) {
                LayoutContext ctx = new LayoutContext(unit, positions);
                ImportRules.check(ctx);
                new LayoutScanner(ctx).scan(unit, null);
            }

            if (reportParseErrors(diagnostics)) {
                System.exit(2);
            }
        }
    }

    private static boolean reportParseErrors(DiagnosticCollector<JavaFileObject> diagnostics) {
        boolean failed = false;
        for (Diagnostic<? extends JavaFileObject> diagnostic : diagnostics.getDiagnostics()) {
            if (diagnostic.getKind() == Diagnostic.Kind.ERROR) {
                JavaFileObject source = diagnostic.getSource();
                String name = source == null ? "Java source" : source.getName();
                System.err.println(name + ":" + diagnostic.getLineNumber() + ": " + diagnostic.getMessage(Locale.ROOT));
                failed = true;
            }
        }
        return failed;
    }
}
