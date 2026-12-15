package com.capo.ast_weaver_java;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import com.capo.ast_weaver_java.services.weave.Environment;
import com.capo.ast_weaver_java.services.weave.ErrorCode;
import com.capo.ast_weaver_java.services.weave.PayloadException;
import com.capo.ast_weaver_java.services.weave.WeaveException;
import com.capo.ast_weaver_java.services.weave.WeaveOptions;
import com.capo.ast_weaver_java.services.weave.WeavePolicy;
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
import java.nio.file.StandardCopyOption;
import java.util.List;
import java.util.Optional;

/**
 * The code-weaver command line: a plain {@code main}, no framework context. Prints exactly
 * one JSON {@link WeaveResult} on stdout and maps the outcome to the exit code
 * (0 applied, 2 no-op - or 0 with {@code --no-op-exit-zero} for callers that treat any non-zero as failure, 1 usage/internal, 3-6 typed failures); human-readable errors go to stderr.
 */
public final class AstWeaverJavaApplication {

    private static final String USAGE = "Usage: java -jar ast_weaver_java-<version>.jar --root <project_root>"
        + " --changes-json <payload_path> [--classpath <cp>] [--semantic-mode fail|warn] [--verbose] [--no-op-exit-zero]"
        + " [--default-visibility public|keep] [--source-root-pattern <regex>]"
        + " [--release <version>] [--corpus-dir <dir>] [--corpus-max-files <n>]"
        + " (--classpath also accepts @<file>, e.g. the output of mvn dependency:build-classpath)";

    private static final ObjectMapper MAPPER = new ObjectMapper();

    private AstWeaverJavaApplication() {
    }

    public static void main(String[] args) {
        System.exit(execute(args, System.out, System.err));
    }

    /** Runs one weave and returns the process exit code. */
    public static int execute(String[] args, PrintStream out, PrintStream err) {
        boolean verbose = List.of(args).contains("--verbose");
        boolean noOpIsZero = List.of(args).contains("--no-op-exit-zero");
        WeaveResult result;
        String[] resolvedTarget = new String[1];
        try {
            result = weaveFrom(resolvedTarget, args);
        } catch (Throwable ex) {
            result = failureOf(ex);
            if (resolvedTarget[0] != null) {
                result = result.withTargetFile(resolvedTarget[0]);
            }
            err.println("ERROR: " + messageOf(ex));
            if (verbose) {
                ex.printStackTrace(err);
            }
        }
        out.println(toJson(result));
        return noOpIsZero && "no_op".equals(result.status()) ? 0 : result.exitCode();
    }

    private static WeaveResult weaveFrom(String[] resolvedTarget, String... args) throws IOException {
        CliOptions options = parseOptions(args).orElseThrow(() -> new UsageException(USAGE));
        try {
            CoderChangesPayload payload = MAPPER.readValue(options.changesJson().toFile(), CoderChangesPayload.class);
            Path targetPath = resolveWithinRoot(options.root(), payload.targetFile());
            resolvedTarget[0] = targetPath.toString();
            return JavaASTWeaver.weave(targetPath, payload, options.weaveOptionsFor(targetPath));
        } catch (IOException | RuntimeException failure) {
            recordRejection(options, failure);
            throw failure;
        }
    }

    /**
     * Opt-in ({@code --corpus-dir}): a payload-caused failure is copied there as a replayable
     * regression case, and the directory is capped (oldest samples go first). Best effort,
     * never fatal, and without the flag nothing is ever written.
     */
    private static void recordRejection(CliOptions options, Throwable failure) {
        Path corpus = options.environment().corpusDirectory();
        if (corpus == null || !WeaveException.PAYLOAD.equals(failureOf(failure).category())) {
            return;
        }
        try {
            Files.createDirectories(corpus);
            String name = options.changesJson().getFileName().toString().replaceAll("[^A-Za-z0-9_.-]", "_");
            Files.copy(options.changesJson(), corpus.resolve(String.format("%019d-%s", System.nanoTime(), name)),
                StandardCopyOption.REPLACE_EXISTING);
            capCorpus(corpus, options.environment().corpusMaxFiles());
        } catch (IOException | RuntimeException ignored) {
            // the corpus is a convenience: losing a sample must never mask the real failure
        }
    }

    private static void capCorpus(Path corpus, int maxFiles) throws IOException {
        try (var files = Files.list(corpus)) {
            List<Path> samples = files.filter(Files::isRegularFile).sorted().toList();
            for (int i = 0; i < samples.size() - maxFiles; i++) {
                Files.deleteIfExists(samples.get(i));
            }
        }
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
        } else if (error instanceof JsonProcessingException) {
            code = ErrorCode.PAYLOAD_INVALID;
        } else if (error instanceof IOException || error instanceof UncheckedIOException) {
            code = ErrorCode.IO_ERROR;
        } else {
            // Untyped failures (NPE, IllegalState/Argument from a library, StackOverflowError, ...)
            // are the weaver's own bugs: never blame the coder for them.
            code = ErrorCode.INTERNAL_ERROR;
            diagnostics = List.of(error.getClass().getSimpleName() + ": " + messageOf(error));
        }
        WeaveResult failed = WeaveResult.failed(code,
            category != null ? category : WeaveException.categoryOf(code), null, diagnostics);
        return error instanceof WeaveException typed && typed.hint() != null
            ? failed.withHints(List.of(typed.hint())) : failed;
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

    private static final List<String> VALUE_FLAGS = List.of("--root", "--changes-json", "--classpath",
        "--semantic-mode", "--default-visibility", "--source-root-pattern", "--release", "--corpus-dir",
        "--corpus-max-files");

    private static Optional<CliOptions> parseOptions(String... args) throws IOException {
        Path root = null;
        Path changesJson = null;
        String classpath = null;
        boolean warnOnly = false;
        boolean modeGiven = false;
        boolean defaultPublic = true;
        String sourceRoot = null;
        String release = null;
        Path corpusDir = null;
        int corpusMax = 0;
        for (int i = 0; i < args.length; i++) {
            String flag = args[i];
            if ("--verbose".equals(flag) || "--no-op-exit-zero".equals(flag)) {
                continue;
            }
            if (!VALUE_FLAGS.contains(flag)) {
                throw new UsageException("Unknown argument '" + flag + "'. " + USAGE);
            }
            if (i + 1 >= args.length || args[i + 1].startsWith("--")) {
                throw new UsageException("Missing value for " + flag + ". " + USAGE);
            }
            String value = args[++i];
            switch (flag) {
                case "--root" -> root = Path.of(value).toAbsolutePath().normalize();
                case "--changes-json" -> changesJson = Path.of(value).toAbsolutePath().normalize();
                case "--classpath" -> classpath = classpathOf(value);
                case "--default-visibility" -> defaultPublic = visibilityIsPublic(value);
                case "--source-root-pattern" -> sourceRoot = value;
                case "--release" -> release = value;
                case "--corpus-dir" -> corpusDir = Path.of(value).toAbsolutePath().normalize();
                case "--corpus-max-files" -> corpusMax = positiveInt(flag, value);
                default -> {
                    warnOnly = semanticModeIsWarn(value);
                    modeGiven = true;
                }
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
        Environment environment;
        try {
            environment = Environment.DEFAULT.withCorpus(corpusDir, corpusMax).withRelease(release);
        } catch (IllegalArgumentException invalid) {
            throw new UsageException("--release: " + invalid.getMessage());
        }
        return Optional.of(new CliOptions(root.toRealPath(), changesJson, classpath, warnOnly, modeGiven,
            policyOf(defaultPublic, sourceRoot), environment));
    }

    private static int positiveInt(String flag, String value) {
        try {
            int number = Integer.parseInt(value);
            if (number > 0) {
                return number;
            }
        } catch (NumberFormatException notANumber) {
            // reported below
        }
        throw new UsageException(flag + " must be a positive integer but was '" + value + "'");
    }

    /**
     * A classpath given inline, or as {@code @<file>}: the file's content (what
     * {@code mvn dependency:build-classpath -Dmdep.outputFile=<file>} writes), several lines
     * joined with the platform path separator.
     */
    private static String classpathOf(String value) throws IOException {
        if (!value.startsWith("@")) {
            return value;
        }
        Path file = Path.of(value.substring(1)).toAbsolutePath().normalize();
        if (!Files.isRegularFile(file)) {
            throw new UsageException("Classpath file not found: " + file);
        }
        String joined = String.join(java.io.File.pathSeparator, Files.readAllLines(file).stream()
            .map(String::strip).filter(line -> !line.isEmpty()).toList());
        if (joined.isEmpty()) {
            throw new UsageException("Classpath file is empty: " + file);
        }
        return joined;
    }

    /**
     * The nearest compiled-classes directory at or above the target, up to the root: the
     * module's own output in a multi-module build, the root's otherwise.
     */
    private static String detectClasspath(Path root, Path target) {
        Path directory = target.getParent();
        while (directory != null && directory.startsWith(root)) {
            for (String candidate : List.of("target/classes", "build/classes/java/main")) {
                if (Files.isDirectory(directory.resolve(candidate))) {
                    return directory.resolve(candidate).toString();
                }
            }
            directory = directory.getParent();
        }
        return null;
    }

    private static boolean visibilityIsPublic(String value) {
        if (!"public".equals(value) && !"keep".equals(value)) {
            throw new UsageException("--default-visibility must be 'public' or 'keep' but was '" + value + "'");
        }
        return "public".equals(value);
    }

    private static WeavePolicy policyOf(boolean defaultPublic,
            String sourceRoot) {
        try {
            return new WeavePolicy(defaultPublic, sourceRoot);
        } catch (java.util.regex.PatternSyntaxException invalid) {
            throw new UsageException("--source-root-pattern is not a valid regex: " + invalid.getDescription());
        }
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
            throw new PayloadException("targetFile escapes project root: " + targetFile);
        }
        Path resolved;
        try {
            resolved = existing.toRealPath().resolve(existing.relativize(lexical)).normalize();
        } catch (NoSuchFileException danglingLink) {
            throw new PayloadException("targetFile is a symbolic link that cannot be resolved: "
                + targetFile, danglingLink);
        }
        if (!resolved.startsWith(realRoot)) {
            throw new PayloadException("targetFile escapes project root: " + targetFile);
        }
        return resolved;
    }

    private record CliOptions(Path root, Path changesJson, String classpath, boolean warnOnly, boolean modeGiven,
            WeavePolicy policy, Environment environment) {

        /**
         * Without an explicit classpath the semantic gate still runs against the project's compiled
         * classes (nearest module output), with its findings as warnings - siblings may not exist
         * yet in a TDD flow - unless {@code --semantic-mode} says otherwise.
         */
        WeaveOptions weaveOptionsFor(Path target) {
            String effective = classpath != null ? classpath : detectClasspath(root, target);
            boolean warn = classpath == null && !modeGiven || warnOnly;
            return new WeaveOptions(effective, warn, policy, environment);
        }
    }
}
