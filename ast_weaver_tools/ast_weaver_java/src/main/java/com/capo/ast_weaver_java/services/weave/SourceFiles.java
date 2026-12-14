package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ParseProblemException;
import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.printer.lexicalpreservation.LexicalPreservingPrinter;

import java.io.IOException;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentMap;
import java.util.concurrent.locks.ReentrantLock;

/**
 * The file boundary of the weave: load with lexical preservation, render, run the
 * {@link SyntaxGate} before anything touches the disk, and write only on change.
 * If lexical preservation produced text that no longer parses (its known weakness around
 * inserted nodes), the clean printer gets a chance to rescue the write; only when both
 * fail is the weave refused - with the compiler's own diagnostics.
 */
public final class SourceFiles {

    private static final String PRETTY_PRINT_WARNING =
        "lexical preservation fell back to the pretty printer: comments and formatting of the whole file may differ";

    private static final char BOM = '\uFEFF';

    private static final ConcurrentMap<Path, ReentrantLock> JVM_LOCKS = new ConcurrentHashMap<>();

    /** One weave's load-weave-write cycle. */
    @FunctionalInterface
    public interface Cycle {
        void run() throws IOException;
    }

    private SourceFiles() {
    }

    /**
     * Serializes the read-modify-write cycle per target file, across threads (in-JVM lock)
     * and across processes (OS file lock). The lock file lives in the temp directory, keyed
     * by the target's absolute path, so source trees are never polluted and the target's
     * atomic replacement cannot invalidate the lock.
     */
    public static void withLock(Path targetPath, Cycle cycle) throws IOException {
        Path key = targetPath.toAbsolutePath().normalize();
        ReentrantLock jvmLock = JVM_LOCKS.computeIfAbsent(key, ignored -> new ReentrantLock());
        jvmLock.lock();
        try {
            Path lockFile = Path.of(System.getProperty("java.io.tmpdir"),
                "code-weaver-" + HexFormat.of().formatHex(
                    MessageDigest.getInstance("SHA-256")
                        .digest(key.toString().getBytes(StandardCharsets.UTF_8))).substring(0, 32) + ".lock");
            try (FileChannel channel = FileChannel.open(lockFile,
                    StandardOpenOption.CREATE, StandardOpenOption.WRITE);
                 FileLock ignored = channel.lock()) {
                cycle.run();
            }
        } catch (NoSuchAlgorithmException impossible) {
            throw new IllegalStateException(impossible);
        } finally {
            jvmLock.unlock();
        }
    }

    public static CompilationUnit loadExisting(WeaveContext ctx, Path targetPath) throws IOException {
        String source = Files.readString(targetPath, StandardCharsets.UTF_8);
        if (!source.isEmpty() && source.charAt(0) == BOM) {
            source = source.substring(1);
        }
        CompilationUnit cu;
        try {
            cu = ctx.parser().compilationUnit(source);
        } catch (ParseProblemException ex) {
            String first = ex.getProblems().isEmpty() ? "unknown parse problem"
                : ex.getProblems().get(0).getVerboseMessage();
            throw new WeaveException(ErrorCode.TARGET_UNPARSEABLE, "Existing target file does not parse: " + targetPath
                + " (" + ex.getProblems().size() + " problem(s); first: " + ParseErrors.firstLineOf(first) + ")", ex);
        }
        LexicalPreservingPrinter.setup(cu);
        return cu;
    }

    /** Renders, validates and writes; returns whether the bytes on disk changed. */
    public static boolean writeValidated(WeaveContext ctx, Path targetPath, CompilationUnit cu,
            boolean newFile) throws IOException {
        if (!newFile && ctx.reshaped()) {
            ctx.warn(PRETTY_PRINT_WARNING + " (a re-declared member could not be tracked)");
        }
        String rendered = render(ctx, cu, newFile || ctx.reshaped());
        List<String> problems = ctx.gate().problems(rendered);
        if (!problems.isEmpty() && !newFile) {
            String plain = cu.toString();
            List<String> plainProblems = ctx.gate().problems(plain);
            if (plainProblems.isEmpty()) {
                ctx.warn(PRETTY_PRINT_WARNING + " (lexical output did not parse)");
                rendered = plain;
                problems = plainProblems;
            }
        }
        if (!problems.isEmpty()) {
            throw new WeaveException(ErrorCode.GATE_FAILED, "Rendered source does not parse: "
                + String.join("; ", problems), problems, null);
        }
        applySemanticGate(ctx, targetPath, rendered);
        return writeIfChanged(targetPath, rendered);
    }

    private static void applySemanticGate(WeaveContext ctx, Path targetPath, String rendered) {
        if (!ctx.options().semanticGateEnabled()) {
            return;
        }
        List<String> findings = ctx.gate().semanticProblems(rendered,
            targetPath.getFileName().toString(), ctx.options().classpath());
        if (findings.isEmpty()) {
            return;
        }
        if (ctx.options().semanticWarnOnly()) {
            findings.forEach(finding -> ctx.warn("semantic: " + finding));
            return;
        }
        List<String> diagnostics = findings.stream().map(finding -> "semantic: " + finding).toList();
        throw new WeaveException(ErrorCode.GATE_FAILED, "Semantic gate rejected the rendered source: "
            + String.join("; ", findings), diagnostics, WeaveException.SEMANTIC, null);
    }

    private static String restoreFileStyle(String rendered, String previous) {
        if (previous == null) {
            return rendered;
        }
        String text = rendered;
        if (previous.contains("\r\n")) {
            text = text.replace("\r\n", "\n").replace("\n", "\r\n");
        }
        return !previous.isEmpty() && previous.charAt(0) == BOM && !text.startsWith(String.valueOf(BOM))
            ? BOM + text : text;
    }

    private static String render(WeaveContext ctx, CompilationUnit cu, boolean plain) {
        if (plain) {
            return cu.toString();
        }
        try {
            return LexicalPreservingPrinter.print(cu);
        } catch (RuntimeException ex) {
            ctx.warn(PRETTY_PRINT_WARNING + " (lexical printer failed: " + ex + ")");
            return cu.toString();
        }
    }

    private static boolean writeIfChanged(Path targetPath, String rendered) throws IOException {
        Path target = targetPath.toAbsolutePath().normalize();
        String previous = Files.isRegularFile(target) ? Files.readString(target, StandardCharsets.UTF_8) : null;
        String content = restoreFileStyle(rendered, previous);
        if (content.equals(previous)) {
            return false;
        }
        Path parent = target.getParent();
        Files.createDirectories(parent);
        Path temp = Files.createTempFile(parent, "." + target.getFileName() + ".", ".tmp");
        try {
            Files.writeString(temp, content, StandardCharsets.UTF_8);
            try {
                Files.move(temp, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            } catch (AtomicMoveNotSupportedException unsupported) {
                Files.move(temp, target, StandardCopyOption.REPLACE_EXISTING);
            }
        } finally {
            Files.deleteIfExists(temp);
        }
        return true;
    }
}
