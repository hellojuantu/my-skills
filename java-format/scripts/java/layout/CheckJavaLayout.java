import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;

import javax.tools.Diagnostic;
import javax.tools.DiagnosticCollector;
import javax.tools.JavaCompiler;
import javax.tools.JavaFileObject;
import javax.tools.StandardJavaFileManager;
import javax.tools.StandardLocation;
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
            files.setLocation(StandardLocation.CLASS_PATH, List.of());
            boolean types = args.length > 0 && args[0].equals("--types");
            List<String> paths = Arrays.asList(args).subList(types ? 1 : 0, args.length);
            JavacTask parser = (JavacTask) compiler.getTask( //
                null, //
                files, //
                diagnostics, //
                List.of("-proc:none", "-implicit:none"), //
                null, //
                files.getJavaFileObjectsFromStrings(paths) //
            );

            Trees trees = Trees.instance(parser);
            SourcePositions positions = trees.getSourcePositions();
            List<LayoutContext> contexts = new ArrayList<>();
            for (CompilationUnitTree unit : parser.parse()) {
                LayoutContext ctx = new LayoutContext(unit, positions);
                contexts.add(ctx);
                ImportRules.check(ctx);
                new DeclarationRules(ctx, trees).scan(unit, null);
                new LayoutScanner(ctx).scan(unit, null);
                new ControlFlowReadability(ctx).scan(unit, 0);
            }

            if (reportParseErrors(diagnostics)) {
                System.exit(2);
            }

            if (types) {
                // Resolve JDK symbols only after syntax checks. Snapshots may lack project dependencies.
                parser.analyze();
                for (LayoutContext ctx : contexts) {
                    new ApiUsageRules(ctx, trees, parser).scan(ctx.getUnit(), null);
                    new JavaStandardRules(ctx, trees, parser).scan(ctx.getUnit(), null);
                }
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
