package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ParseProblemException;
import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.body.EnumConstantDeclaration;
import com.github.javaparser.ast.body.FieldDeclaration;
import com.github.javaparser.ast.body.MethodDeclaration;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.expr.SimpleName;

import java.io.IOException;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.locks.ReentrantLock;

/**
 * The file boundary of the weave: load (plain parse plus a {@link FileSnapshot} of where
 * everything sits), render by range, run the {@link SyntaxGate} before anything touches the
 * disk, and write only on change. If the range rendering is not exact (it must re-parse to
 * the woven AST) or its text no longer parses, the whole file is printed instead; only when
 * that fails too is the weave refused - with the compiler's own diagnostics.
 */
public final class SourceFiles {

    private static final String PRETTY_PRINT_WARNING =
        "range rendering fell back to the pretty printer: comments and formatting of the whole file may differ";

    private static final String TYPE_REPRINT_WARNING =
        "range rendering fell back to reprinting the changed type(s): their formatting may differ";

    private static final int LOCK_STRIPES = 64;

    /** Fixed-size striped in-JVM locks: memory stays bounded however many distinct files are woven. */
    private static final ReentrantLock[] JVM_LOCKS = new ReentrantLock[LOCK_STRIPES];

    static {
        for (int i = 0; i < LOCK_STRIPES; i++) {
            JVM_LOCKS[i] = new ReentrantLock();
        }
    }

    /** One weave's load-weave-write cycle. */
    @FunctionalInterface
    public interface Cycle {
        void run() throws IOException;
    }

    private SourceFiles() {
    }

    /** How long a weave waits for the per-file lock before failing fast. */
    public static final long LOCK_TIMEOUT_MILLIS = 60_000;

    private static final long LOCK_POLL_MILLIS = 20;

    /**
     * A retiring holder deletes its marked lock file right away, so a reopen that keeps finding
     * the mark for this long means the path points at the leftover of a crashed or failed
     * retirement: the waiter that holds its lock clears the mark and reuses the file.
     */
    private static final long STALE_AFTER_MILLIS = 500;

    /**
     * Serializes the read-modify-write cycle per target file, across threads (in-JVM lock)
     * and across processes (OS file lock). The lock file lives in the temp directory, keyed
     * by the target's absolute path, so source trees are never polluted and the target's
     * atomic replacement cannot invalidate the lock. Waiting is bounded: past the timeout the
     * weave fails with {@code IO_ERROR} instead of spinning, and a lock file left marked by a
     * dead holder is reclaimed after {@link #STALE_AFTER_MILLIS}.
     */
    public static void withLock(Path targetPath, Cycle cycle) throws IOException {
        withLock(targetPath, Environment.DEFAULT, LOCK_TIMEOUT_MILLIS, cycle);
    }

    public static void withLock(Path targetPath, long timeoutMillis, Cycle cycle) throws IOException {
        withLock(targetPath, Environment.DEFAULT, timeoutMillis, cycle);
    }

    /**
     * The lock is keyed by the REAL path of the target (symlinks resolved, also for a file that
     * does not exist yet), so every path to one file shares one lock; lock files live in the
     * environment's per-user directory.
     */
    public static void withLock(Path targetPath, Environment environment, long timeoutMillis, Cycle cycle)
            throws IOException {
        Path key = AtomicWriter.realTarget(targetPath);
        long deadline = System.nanoTime() + timeoutMillis * 1_000_000L;
        ReentrantLock jvmLock = JVM_LOCKS[Math.floorMod(key.hashCode(), LOCK_STRIPES)];
        try {
            if (!jvmLock.tryLock(timeoutMillis, java.util.concurrent.TimeUnit.MILLISECONDS)) {
                throw lockTimeout(key, timeoutMillis);
            }
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new WeaveException(ErrorCode.IO_ERROR, "Interrupted while waiting for the lock on " + key,
                interrupted);
        }
        try {
            Path lockFile = lockFileFor(environment.preparedLockDirectory(), key);
            long markedSince = 0;
            while (true) {
                try (FileChannel channel = openLockFile(lockFile)) {
                    FileLock held = acquire(channel, deadline, key, timeoutMillis);
                    try (held) {
                        if (channel.size() > 0) {
                            if (markedSince == 0) {
                                markedSince = System.nanoTime();
                            }
                            if (System.nanoTime() - markedSince < STALE_AFTER_MILLIS * 1_000_000L) {
                                pause(key);
                                continue;   // a live holder is retiring this file: reopen the path
                            }
                            channel.truncate(0);   // the path keeps pointing at a dead mark: reclaim it
                        }
                        markedSince = 0;
                        try {
                            cycle.run();
                        } finally {
                            retire(channel, lockFile);
                        }
                        return;
                    }
                }
            }
        } finally {
            jvmLock.unlock();
        }
    }

    static Path lockFileFor(Path lockDirectory, Path realTarget) {
        try {
            return lockDirectory.resolve("code-weaver-" + HexFormat.of().formatHex(
                MessageDigest.getInstance("SHA-256").digest(realTarget.toString()
                    .getBytes(StandardCharsets.UTF_8))).substring(0, 32) + ".lock");
        } catch (NoSuchAlgorithmException impossible) {
            throw new IllegalStateException(impossible);
        }
    }

    /** Lock files are private to the user ({@code rw-------}) where the file system knows permissions. */
    private static FileChannel openLockFile(Path lockFile) throws IOException {
        java.util.Set<StandardOpenOption> options = java.util.Set.of(StandardOpenOption.CREATE,
            StandardOpenOption.WRITE);
        if (java.nio.file.FileSystems.getDefault().supportedFileAttributeViews().contains("posix")) {
            return FileChannel.open(lockFile, options, java.nio.file.attribute.PosixFilePermissions
                .asFileAttribute(java.nio.file.attribute.PosixFilePermissions.fromString("rw-------")));
        }
        return FileChannel.open(lockFile, options);
    }

    /** Polls for the OS lock until the deadline; never blocks indefinitely. */
    private static FileLock acquire(FileChannel channel, long deadline, Path key, long timeoutMillis)
            throws IOException {
        while (true) {
            try {
                FileLock lock = channel.tryLock();
                if (lock != null) {
                    return lock;
                }
            } catch (java.nio.channels.OverlappingFileLockException heldInThisJvm) {
                // another channel of this JVM holds it: wait like for any other holder
            }
            if (System.nanoTime() - deadline >= 0) {
                throw lockTimeout(key, timeoutMillis);
            }
            try {
                Thread.sleep(LOCK_POLL_MILLIS);
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                throw new WeaveException(ErrorCode.IO_ERROR, "Interrupted while waiting for the lock on " + key,
                    interrupted);
            }
        }
    }

    private static WeaveException lockTimeout(Path key, long timeoutMillis) {
        return new WeaveException(ErrorCode.IO_ERROR, "Timed out after " + timeoutMillis + " ms waiting for the lock"
            + " on " + key + ": another weave is still running on this file (or a crashed one left its lock)");
    }

    private static void pause(Path key) {
        try {
            Thread.sleep(LOCK_POLL_MILLIS);
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new WeaveException(ErrorCode.IO_ERROR, "Interrupted while waiting for the lock on " + key,
                interrupted);
        }
    }

    /**
     * Removes the lock file while still holding the lock. A process already waiting on the
     * old file would otherwise lock a deleted inode, so the file is first marked (one byte):
     * every waiter checks the mark after acquiring and reclaims or retries.
     */
    private static void retire(FileChannel channel, Path lockFile) {
        try {
            channel.write(java.nio.ByteBuffer.wrap(new byte[] {1}), 0);
            Files.deleteIfExists(lockFile);
        } catch (IOException | RuntimeException ignored) {
            // a stale lock file is harmless now: the next waiter reclaims it
        }
    }

    public static CompilationUnit loadExisting(WeaveContext ctx, Path targetPath) throws IOException {
        String source = FileStyle.withoutBom(FileStyle.readUtf8(targetPath));
        ctx.rememberOriginal(source);
        CompilationUnit cu;
        try {
            cu = ctx.parser().compilationUnit(source);
        } catch (ParseProblemException ex) {
            String first = ex.getProblems().isEmpty() ? "unknown parse problem"
                : ex.getProblems().get(0).getVerboseMessage();
            throw new WeaveException(ErrorCode.TARGET_UNPARSEABLE, "Existing target file does not parse: " + targetPath
                + " (" + ex.getProblems().size() + " problem(s); first: " + ParseErrors.summary(first) + ")", ex);
        }
        ctx.rememberSnapshot(FileSnapshot.take(source, cu));
        return cu;
    }

    /** Renders, validates and writes; returns whether the bytes on disk changed. */
    public static boolean writeValidated(WeaveContext ctx, Path targetPath, CompilationUnit cu,
            boolean newFile) throws IOException {
        String fileName = targetPath.getFileName().toString();
        String rendered = render(ctx, cu, newFile);
        GateReport report = ctx.gate().analyze(rendered, fileName, ctx.options().classpath(),
            ctx.options().environment().release());
        if (report.hasSyntaxErrors() && !newFile) {
            String plain = reprint(ctx, cu, " (range output did not parse)");
            GateReport plainReport = ctx.gate().analyze(plain, fileName, ctx.options().classpath(),
                ctx.options().environment().release());
            if (!plainReport.hasSyntaxErrors()) {
                rendered = plain;
                report = plainReport;
            }
        }
        List<String> syntax = GateReport.render(report.of(GateReport.Category.SYNTAX));
        if (!syntax.isEmpty()) {
            throw new WeaveException(ErrorCode.GATE_FAILED, "Rendered source does not parse: "
                + String.join("; ", syntax), syntax, null);
        }
        judge(ctx, fileName, report, cu, rendered);
        return AtomicWriter.writeIfChanged(targetPath, rendered);
    }

    private static final int MAX_UNVERIFIED_WARNINGS = 5;

    /**
     * What the single compiler pass means for the write. STRUCTURAL errors always count (only
     * the ones this weave introduced fail; older ones are warnings). With a classpath the
     * UNRESOLVED and SEMANTIC findings are real errors (refusal, or warnings in warn mode);
     * without one they cannot be trusted and are reported as warnings.
     */
    private static void judge(WeaveContext ctx, String fileName, GateReport report, CompilationUnit woven,
            String rendered) {
        List<GateReport.Finding> structural = report.of(GateReport.Category.STRUCTURAL);
        if (!structural.isEmpty()) {
            List<GateReport.Finding> introduced = introducedBy(ctx, fileName, structural,
                Set.of(GateReport.Category.STRUCTURAL), ctx.options().classpath());
            if (!introduced.isEmpty()) {
                List<String> diagnostics = introduced.stream().map(f -> "structural: " + f.render()).toList();
                throw new WeaveException(ErrorCode.GATE_FAILED, "Rendered source violates the language rules: "
                    + String.join("; ", GateReport.render(introduced)), diagnostics, WeaveException.PAYLOAD, null);
            }
            structural.forEach(finding -> ctx.warn("pre-existing structural error (not introduced by this"
                + " weave): " + finding.render()));
        }
        List<GateReport.Finding> unresolved = report.of(GateReport.Category.UNRESOLVED);
        List<GateReport.Finding> semantic = report.of(GateReport.Category.SEMANTIC);
        if (!ctx.options().semanticGateEnabled()) {
            List<GateReport.Finding> attribution = new java.util.ArrayList<>(unresolved);
            attribution.addAll(semantic);
            if (!attribution.isEmpty()) {
                rejectDanglingReferences(ctx, fileName, attribution, woven, rendered);
            }
            warnCapped(ctx, "unresolved (no classpath): ", unresolved);
            warnCapped(ctx, "unverified (no classpath): ", semantic);
            return;
        }
        List<GateReport.Finding> findings = new java.util.ArrayList<>(unresolved);
        findings.addAll(semantic);
        if (findings.isEmpty()) {
            return;
        }
        // N9: the same baseline-diff fairness as structural — only findings this weave INTRODUCED
        // fail; pre-existing semantic errors (the original analyzed with the SAME classpath) warn.
        List<GateReport.Finding> introduced = introducedBy(ctx, fileName, findings,
            Set.of(GateReport.Category.UNRESOLVED, GateReport.Category.SEMANTIC), ctx.options().classpath());
        List<String> introducedIds = introduced.stream().map(GateReport.Finding::identity)
            .collect(java.util.stream.Collectors.toCollection(java.util.ArrayList::new));
        for (GateReport.Finding finding : findings) {
            if (!introducedIds.remove(finding.identity())) {
                ctx.warn("pre-existing semantic finding (not introduced by this weave): " + finding.render());
            }
        }
        if (introduced.isEmpty()) {
            return;
        }
        if (ctx.options().semanticWarnOnly()) {
            introduced.forEach(finding -> ctx.warn("semantic: " + finding.render()));
            return;
        }
        List<String> diagnostics = introduced.stream().map(finding -> "semantic: " + finding.render()).toList();
        throw new WeaveException(ErrorCode.GATE_FAILED, "Semantic gate rejected the rendered source: "
            + String.join("; ", GateReport.render(introduced)), diagnostics, WeaveException.SEMANTIC, null);
    }

    /**
     * D8: an unresolved symbol the weave INTRODUCED that names a member the ORIGINAL file declared
     * (field, method, nested type, enum constant, record component) is a dangling reference left by a
     * REMOVE or RENAME. It is locally decidable, so it fails even without a classpath. Unresolved
     * names the original never declared keep their warning (a sibling unit may not exist yet).
     */
    private static void rejectDanglingReferences(WeaveContext ctx, String fileName,
            List<GateReport.Finding> attribution, CompilationUnit woven, String rendered) {
        Set<String> removed = removedNames(ctx, woven);
        if (removed.isEmpty()) {
            return;
        }
        List<GateReport.Finding> introduced = introducedBy(ctx, fileName, attribution,
            Set.of(GateReport.Category.UNRESOLVED, GateReport.Category.SEMANTIC), null);
        // javac words some errors without the name (a single overload reads "incompatible types"), so the
        // identifiers on the source line it points at decide too: comments and literals are not references.
        Map<Long, Set<String>> identifiers = identifiersByLine(ctx, rendered);
        List<GateReport.Finding> dangling = introduced.stream()
            .filter(finding -> removed.stream().anyMatch(name -> mentions(finding.message(), name)
                || identifiers.getOrDefault(finding.line(), Set.of()).contains(name)))
            .toList();
        if (dangling.isEmpty()) {
            return;
        }
        List<String> diagnostics = dangling.stream().map(finding -> "dangling: " + finding.render()).toList();
        throw new WeaveException(ErrorCode.GATE_FAILED, "Rendered source refers to a member this weave removed or"
            + " renamed (a dangling reference): " + String.join("; ", GateReport.render(dangling)),
            diagnostics, WeaveException.PAYLOAD, null)
            .withHint("update or remove the references to it in the same file, or leave the member in place");
    }

    private static Map<Long, Set<String>> identifiersByLine(WeaveContext ctx, String source) {
        Map<Long, Set<String>> identifiers = new java.util.HashMap<>();
        ctx.parser().compilationUnit(source).findAll(SimpleName.class).forEach(name ->
            name.getRange().ifPresent(range -> identifiers
                .computeIfAbsent((long) range.begin.line, line -> new HashSet<>()).add(name.getIdentifier())));
        return identifiers;
    }

    /** Whether a javac message names {@code name} as a whole identifier (not as part of a longer one). */
    private static boolean mentions(String message, String name) {
        return java.util.regex.Pattern.compile("(?<![\\w$])" + java.util.regex.Pattern.quote(name) + "(?![\\w$])")
            .matcher(message).find();
    }

    /**
     * The simple names of declarations the ORIGINAL file had and the woven unit no longer has: removed,
     * renamed, or re-signed (an overload removed while its name survives still counts). Empty for a new file.
     */
    private static Set<String> removedNames(WeaveContext ctx, CompilationUnit woven) {
        Set<String> removed = new HashSet<>();
        if (ctx.originalSource().isEmpty()) {
            return removed;
        }
        CompilationUnit original;
        try {
            original = ctx.parser().compilationUnit(ctx.originalSource().get());
        } catch (RuntimeException unparseable) {
            return removed;
        }
        Map<String, String> now = declarationKeys(woven);
        declarationKeys(original).forEach((key, name) -> {
            if (!now.containsKey(key)) {
                removed.add(name);
            }
        });
        return removed;
    }

    /** Identity key -> simple name for every member-level declaration of the unit. */
    private static Map<String, String> declarationKeys(CompilationUnit unit) {
        Map<String, String> keys = new LinkedHashMap<>();
        unit.findAll(TypeDeclaration.class).forEach(type -> keys.put("type " + type.getNameAsString(),
            type.getNameAsString()));
        unit.findAll(MethodDeclaration.class).forEach(method -> keys.put(Identity.keyOf(method),
            method.getNameAsString()));
        unit.findAll(FieldDeclaration.class).forEach(field -> field.getVariables().forEach(variable ->
            keys.put("field " + variable.getNameAsString(), variable.getNameAsString())));
        unit.findAll(EnumConstantDeclaration.class).forEach(constant -> keys.put("enum-const "
            + constant.getNameAsString(), constant.getNameAsString()));
        unit.findAll(RecordDeclaration.class).forEach(record -> record.getParameters().forEach(component ->
            keys.put("component " + component.getNameAsString(), component.getNameAsString())));
        return keys;
    }

    private static void warnCapped(WeaveContext ctx, String prefix, List<GateReport.Finding> findings) {
        findings.stream().limit(MAX_UNVERIFIED_WARNINGS).forEach(finding -> ctx.warn(prefix + finding.render()));
        if (findings.size() > MAX_UNVERIFIED_WARNINGS) {
            ctx.warn(prefix + "+" + (findings.size() - MAX_UNVERIFIED_WARNINGS) + " more");
        }
    }

    /**
     * The findings this weave INTRODUCED: the rendered file's findings of the given categories
     * minus the ones the original file already had (multiset by {@link GateReport.Finding#identity};
     * lines shift, so they are ignored). The original is analyzed with the SAME classpath and release, and only
     * when there is something to compare.
     */
    private static List<GateReport.Finding> introducedBy(WeaveContext ctx, String fileName,
            List<GateReport.Finding> rendered, Set<GateReport.Category> categories, String classpath) {
        if (ctx.originalSource().isEmpty()) {
            return rendered;
        }
        List<String> baseline = new java.util.ArrayList<>(ctx.gate().analyze(ctx.originalSource().get(), fileName,
            classpath, ctx.options().environment().release())
            .findings().stream().filter(finding -> categories.contains(finding.category()))
            .map(GateReport.Finding::identity).toList());
        List<GateReport.Finding> introduced = new java.util.ArrayList<>();
        for (GateReport.Finding finding : rendered) {
            if (!baseline.remove(finding.identity())) {
                introduced.add(finding);
            }
        }
        return introduced;
    }

    /**
     * A new file is printed whole. An existing one is rendered by range: only the text of what
     * the weave changed is rewritten ({@link RangeRenderer}); the result is accepted only if it
     * re-parses to exactly the woven AST, otherwise the whole file is printed (with a warning).
     */
    private static String render(WeaveContext ctx, CompilationUnit cu, boolean newFile) {
        if (newFile || ctx.snapshot().isEmpty()) {
            return cu.toString();
        }
        java.util.Optional<String> ranged = RangeRenderer.render(ctx.snapshot().get(), cu, ctx.nameEdits());
        if (ranged.isPresent() && matchesAst(ctx, ranged.get(), cu)) {
            return ranged.get();
        }
        return reprint(ctx, cu, " (the changes could not be placed by range)");
    }

    /** Only the changed top-level types when that reproduces the woven AST; the whole file otherwise. */
    private static String reprint(WeaveContext ctx, CompilationUnit cu, String reason) {
        java.util.Optional<String> types = ctx.originalSource().flatMap(source ->
            TypeReprinter.render(source, ctx.parser().compilationUnit(source), cu));
        if (types.isPresent() && matchesAst(ctx, types.get(), cu)) {
            ctx.warn(TYPE_REPRINT_WARNING + reason);
            return types.get();
        }
        ctx.warn(PRETTY_PRINT_WARNING + reason);
        ctx.markWholeFileReprint();
        return cu.toString();
    }

    private static boolean matchesAst(WeaveContext ctx, String rendered, CompilationUnit woven) {
        try {
            return Identity.sameStructure(ctx.parser().compilationUnit(rendered), woven);
        } catch (RuntimeException unparseable) {
            return false;
        }
    }
}
