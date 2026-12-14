package com.capo.ast_extractor;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;

import java.io.PrintStream;
import java.nio.file.Path;
import java.util.List;

/**
 * The AST extractor command line: a plain {@code main}, no framework context. Prints exactly one
 * JSON document on stdout and maps the outcome to the exit code (0 ok, 2 target not found,
 * 3 method not found, 4 source unparseable, 6 I/O, 1 usage/internal); the human-readable error
 * goes to stderr, with a stack trace under {@code --verbose}.
 *
 * <pre>
 * extract  : -s &lt;src/main/java&gt; -t &lt;pkg.Class&gt; -m &lt;method&gt;        every overload + fields
 * contract : --test-file &lt;path&gt; --target-type &lt;Type&gt;               what the unit's own test demands
 * </pre>
 */
public final class AstExtractorApplication {

    private static final String USAGE = "Usage: java -jar ast-extractor.jar -s <src-dir> -t <target-class> "
        + "-m <target-method> | --test-file <path> --target-type <type> [--verbose]";

    private static final ObjectMapper MAPPER = new ObjectMapper();

    private AstExtractorApplication() {
    }

    public static void main(String[] args) {
        System.exit(execute(args, System.out, System.err));
    }

    /** Runs one extraction and returns the process exit code. */
    public static int execute(String[] args, PrintStream out, PrintStream err) {
        boolean verbose = List.of(args).contains("--verbose");
        try {
            out.println(MAPPER.writerWithDefaultPrettyPrinter().writeValueAsString(run(args)));
            return 0;
        } catch (ExtractionException ex) {
            return fail(ex.code(), ex.getMessage(), ex, verbose, out, err);
        } catch (Exception ex) {
            String message = ex.getMessage() == null ? ex.getClass().getSimpleName() : ex.getMessage();
            return fail(ErrorCode.INTERNAL_ERROR, message, ex, verbose, out, err);
        }
    }

    private static ObjectNode run(String[] args) {
        String srcDir = null;
        String targetClass = null;
        String targetMethod = null;
        String testFile = null;
        String targetType = null;
        for (int i = 0; i < args.length; i++) {
            String flag = args[i];
            if ("--verbose".equals(flag)) {
                continue;
            }
            if (i + 1 >= args.length) {
                throw new ExtractionException(ErrorCode.USAGE_ERROR, "Missing value for " + flag + ". " + USAGE);
            }
            String value = args[++i];
            switch (flag) {
                case "-s", "--src-dir" -> srcDir = value;
                case "-t", "--target-class" -> targetClass = value;
                case "-m", "--target-method" -> targetMethod = value;
                case "--test-file" -> testFile = value;
                case "--target-type" -> targetType = value;
                default -> throw new ExtractionException(ErrorCode.USAGE_ERROR,
                    "Unknown argument '" + flag + "'. " + USAGE);
            }
        }
        if (testFile != null && targetType != null) {
            Path file = Path.of(testFile).toAbsolutePath().normalize();
            TestContractEngine.requireReadable(file);
            return new TestContractEngine(MAPPER).extract(file, targetType);
        }
        if (srcDir != null && targetClass != null && targetMethod != null) {
            return new AstExtractorEngine(MAPPER).extract(Path.of(srcDir).toAbsolutePath().normalize(),
                targetClass, targetMethod);
        }
        throw new ExtractionException(ErrorCode.USAGE_ERROR, USAGE);
    }

    private static int fail(ErrorCode code, String message, Exception cause, boolean verbose,
            PrintStream out, PrintStream err) {
        ObjectNode result = MAPPER.createObjectNode();
        result.put("status", "error");
        result.put("errorCode", code.name());
        result.put("message", message);
        out.println(result.toString());
        err.println("ERROR: " + message);
        if (verbose) {
            cause.printStackTrace(err);
        }
        return code.exitCode();
    }
}
