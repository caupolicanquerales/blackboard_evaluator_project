package com.capo.ast_weaver_java;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import com.capo.ast_weaver_java.services.weave.ErrorCode;
import com.capo.ast_weaver_java.services.weave.WeaveException;
import com.capo.ast_weaver_java.services.weave.WeaveOptions;
import com.capo.ast_weaver_java.services.weave.WeaveResult;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;

import java.io.IOException;
import java.io.PrintStream;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;
import java.util.List;
import java.util.Optional;

/**
 * The code-weaver command line: a plain {@code main}, no framework context. Prints exactly
 * one JSON {@link WeaveResult} on stdout and maps the outcome to the exit code
 * (0 applied, 2 no-op, 1 usage/internal, 3-6 typed failures); human-readable errors go to stderr.
 */
public final class AstWeaverJavaApplication {

    private static final String USAGE = "Usage: java -jar code-weaver.jar --root <project_root>"
        + " --changes-json <payload_path> [--classpath <cp>] [--semantic-mode fail|warn] [--verbose]";

    private static final ObjectMapper MAPPER = new ObjectMapper();

    private AstWeaverJavaApplication() {
    }

    public static void main(String[] args) {
        System.exit(execute(args, System.out, System.err));
    }

    /** Runs one weave and returns the process exit code. */
    public static int execute(String[] args, PrintStream out, PrintStream err) {
        boolean verbose = List.of(args).contains("--verbose");
        WeaveResult result;
        try {
            result = weaveFrom(args);
        } catch (Exception ex) {
            result = failureOf(ex);
            err.println("ERROR: " + messageOf(ex));
            if (verbose) {
                ex.printStackTrace(err);
            }
        }
        out.println(toJson(result));
        return result.exitCode();
    }

    private static WeaveResult weaveFrom(String... args) throws IOException {
        CliOptions options = parseOptions(args).orElseThrow(() -> new UsageException(USAGE));
        CoderChangesPayload payload = MAPPER.readValue(options.changesJson().toFile(), CoderChangesPayload.class);
        Path targetPath = resolveWithinRoot(options.root(), payload.targetFile());
        return JavaASTWeaver.weave(targetPath, payload, options.weaveOptions());
    }

    /** The one place that turns a thrown exception into a typed, machine-readable failure. */
    static WeaveResult failureOf(Throwable error) {
        ErrorCode code;
        String category = null;
        List<String> diagnostics = List.of(messageOf(error));
        if (error instanceof WeaveException typed) {
            code = typed.code();
            category = typed.category();
            if (!typed.diagnostics().isEmpty()) {
                diagnostics = typed.diagnostics();
            }
        } else if (error instanceof UsageException) {
            code = ErrorCode.USAGE_ERROR;
        } else if (error instanceof JsonProcessingException
                || error instanceof IllegalArgumentException
                || error instanceof IllegalStateException
                || error instanceof NullPointerException) {
            code = ErrorCode.PAYLOAD_INVALID;
        } else if (error instanceof IOException || error instanceof UncheckedIOException) {
            code = ErrorCode.IO_ERROR;
        } else {
            code = ErrorCode.INTERNAL_ERROR;
        }
        return WeaveResult.failed(code, category != null ? category : WeaveException.categoryOf(code), null,
            diagnostics);
    }

    private static String messageOf(Throwable error) {
        return error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage();
    }

    private static String toJson(WeaveResult result) {
        try {
            return MAPPER.writeValueAsString(result);
        } catch (JsonProcessingException ex) {
            return "{\"status\":\"error\",\"changed\":false,\"errorCode\":\"INTERNAL_ERROR\"}";
        }
    }

    private static final class UsageException extends IllegalArgumentException {

        UsageException(String message) {
            super(message);
        }
    }

    private static Optional<CliOptions> parseOptions(String... args) throws IOException {
        Path root = null;
        Path changesJson = null;
        String classpath = null;
        boolean warnOnly = false;
        for (int i = 0; i < args.length; i++) {
            String flag = args[i];
            if ("--verbose".equals(flag)) {
                continue;
            }
            if (!List.of("--root", "--changes-json", "--classpath", "--semantic-mode").contains(flag)) {
                throw new UsageException("Unknown argument '" + flag + "'. " + USAGE);
            }
            if (i + 1 >= args.length || args[i + 1].startsWith("--")) {
                throw new UsageException("Missing value for " + flag + ". " + USAGE);
            }
            String value = args[++i];
            switch (flag) {
                case "--root" -> root = Path.of(value).toAbsolutePath().normalize();
                case "--changes-json" -> changesJson = Path.of(value).toAbsolutePath().normalize();
                case "--classpath" -> classpath = value;
                default -> warnOnly = semanticModeIsWarn(value);
            }
        }
        if (root == null || changesJson == null) {
            return Optional.empty();
        }
        if (!Files.isDirectory(root)) {
            throw new UsageException("--root is not an existing directory: " + root);
        }
        if (!Files.isRegularFile(changesJson)) {
            throw new UsageException("Changes JSON payload not found at " + changesJson);
        }
        return Optional.of(new CliOptions(root.toRealPath(), changesJson, new WeaveOptions(classpath, warnOnly)));
    }

    private static boolean semanticModeIsWarn(String mode) {
        if (!"fail".equals(mode) && !"warn".equals(mode)) {
            throw new UsageException("--semantic-mode must be 'fail' or 'warn' but was '" + mode + "'");
        }
        return "warn".equals(mode);
    }

    /** Containment is decided on real paths: the deepest existing ancestor is resolved
     *  through symlinks, so a link inside the root cannot lead outside it. */
    private static Path resolveWithinRoot(Path realRoot, String targetFile) throws IOException {
        Path lexical = realRoot.resolve(targetFile).normalize();
        Path existing = lexical;
        while (existing != null && !Files.exists(existing, LinkOption.NOFOLLOW_LINKS)) {
            existing = existing.getParent();
        }
        if (existing == null) {
            throw new IllegalArgumentException("targetFile escapes project root: " + targetFile);
        }
        Path resolved;
        try {
            resolved = existing.toRealPath().resolve(existing.relativize(lexical)).normalize();
        } catch (NoSuchFileException danglingLink) {
            throw new IllegalArgumentException("targetFile is a symbolic link that cannot be resolved: "
                + targetFile, danglingLink);
        }
        if (!resolved.startsWith(realRoot)) {
            throw new IllegalArgumentException("targetFile escapes project root: " + targetFile);
        }
        return resolved;
    }

    private record CliOptions(Path root, Path changesJson, WeaveOptions weaveOptions) {
    }
}
