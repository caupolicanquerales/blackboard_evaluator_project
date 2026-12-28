package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** Stage 4: per-user symlink-safe locks, explicit release level, validated environment. */
class EnvironmentTest {

    @TempDir
    Path dir;

    private static CoderChangesPayload declarations(String export, String... texts) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, "class", null, null, null,
            null, null, null, null, null, List.of(texts));
    }

    // --- R12 ---

    @Test
    @org.junit.jupiter.api.condition.DisabledOnOs(org.junit.jupiter.api.condition.OS.WINDOWS)
    void r12_twoPathsToOneFile_shareOneLock() throws Exception {
        Path real = Files.writeString(dir.resolve("Real.java"), "public class Real { }");
        Path link = Files.createSymbolicLink(dir.resolve("Link.java"), real);
        Environment env = Environment.DEFAULT.withLockDirectory(dir.resolve("locks"));
        CountDownLatch holding = new CountDownLatch(1);
        CountDownLatch release = new CountDownLatch(1);
        Thread holder = new Thread(() -> {
            try {
                SourceFiles.withLock(link, env, 10_000, () -> {
                    holding.countDown();
                    try {
                        release.await(10, TimeUnit.SECONDS);
                    } catch (InterruptedException ignored) {
                        Thread.currentThread().interrupt();
                    }
                });
            } catch (IOException ignored) {
                // only keeps the lock
            }
        });
        holder.start();
        assertThat(holding.await(5, TimeUnit.SECONDS)).isTrue();
        try {
            assertThatThrownBy(() -> SourceFiles.withLock(real, env, 300, () -> { }))
                .isInstanceOfSatisfying(WeaveException.class, ex -> assertThat(ex.code()).isEqualTo(ErrorCode.IO_ERROR));
        } finally {
            release.countDown();
            holder.join();
        }
    }

    @Test
    @org.junit.jupiter.api.condition.DisabledOnOs(org.junit.jupiter.api.condition.OS.WINDOWS)
    void r12_lockKeyOfAMissingFileUnderASymlinkedDirectory_isTheRealOne() throws IOException {
        Path realDir = Files.createDirectory(dir.resolve("realdir"));
        Path linkDir = Files.createSymbolicLink(dir.resolve("linkdir"), realDir);

        assertThat(AtomicWriter.realTarget(linkDir.resolve("New.java")))
            .isEqualTo(realDir.toRealPath().resolve("New.java"));
    }

    @Test
    @org.junit.jupiter.api.condition.DisabledOnOs(org.junit.jupiter.api.condition.OS.WINDOWS)
    void r12_lockDirectoryIsPrivateToTheUser_andLockFilesToo() throws IOException {
        Path locks = dir.resolve("locks");
        Environment env = Environment.DEFAULT.withLockDirectory(locks);
        Path file = dir.resolve("Priv.java");
        String[] lockMode = new String[1];

        SourceFiles.withLock(file, env, 5_000, () -> {
            try (var files = Files.list(locks)) {
                lockMode[0] = PosixFilePermissions.toString(
                    Files.getPosixFilePermissions(files.findFirst().orElseThrow()));
            }
        });

        assertThat(PosixFilePermissions.toString(Files.getPosixFilePermissions(locks))).isEqualTo("rwx------");
        assertThat(lockMode[0]).isEqualTo("rw-------");
    }

    @Test
    @org.junit.jupiter.api.condition.DisabledOnOs(org.junit.jupiter.api.condition.OS.WINDOWS)
    void r12_aLooseExistingLockDirectory_isTightened_andASymlinkedOneRefused() throws IOException {
        Path loose = Files.createDirectory(dir.resolve("loose"));
        Files.setPosixFilePermissions(loose, PosixFilePermissions.fromString("rwxrwxrwx"));
        Environment.DEFAULT.withLockDirectory(loose).preparedLockDirectory();
        Path target = Files.createDirectory(dir.resolve("elsewhere"));
        Path link = Files.createSymbolicLink(dir.resolve("linkedLocks"), target);

        assertThat(PosixFilePermissions.toString(Files.getPosixFilePermissions(loose))).isEqualTo("rwx------");
        assertThatThrownBy(() -> Environment.DEFAULT.withLockDirectory(link).preparedLockDirectory())
            .isInstanceOf(WeaveException.class).hasMessageContaining("not a plain directory");
    }

    @Test
    void r12_defaultLockDirectoryIsPerUser() {
        assertThat(Environment.DEFAULT.lockDirectory().getFileName().toString())
            .startsWith("code-weaver-").isNotEqualTo("code-weaver-");
    }

    // --- R13 ---

    @Test
    void r13_releaseLevelIsEnforcedByTheGate() throws IOException {
        Path old = dir.resolve("Old.java");
        Path current = dir.resolve("Current.java");
        CoderChangesPayload payload = new CoderChangesPayload("t", "x.java", "Old", null, "java", null, null,
            "class", null, null, null, null, null, null, null, null,
            List.of("private int v = switch (1) { default -> 2; };"));

        assertThatThrownBy(() -> JavaASTWeaver.weave(old, payload,
            new WeaveOptions(null, false, WeavePolicy.DEFAULT, Environment.DEFAULT.withRelease("11"))))
            .isInstanceOfSatisfying(WeaveException.class, ex -> assertThat(ex.code()).isEqualTo(ErrorCode.GATE_FAILED));
        assertThat(old).doesNotExist();
        assertThat(JavaASTWeaver.weave(current, new CoderChangesPayload("t", "x.java", "Current", null, "java", null,
            null, "class", null, null, null, null, null, null, null, null,
            List.of("private int v = switch (1) { default -> 2; };")),
            new WeaveOptions(null, false, WeavePolicy.DEFAULT, Environment.DEFAULT.withRelease("21"))).status())
            .isEqualTo("applied");
    }

    @Test
    void r13_releaseIsValidated() {
        assertThatThrownBy(() -> Environment.DEFAULT.withRelease("abc")).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> Environment.DEFAULT.withRelease("3")).isInstanceOf(IllegalArgumentException.class);
        assertThat(Environment.DEFAULT.withRelease(" 17 ").release()).isEqualTo("17");
    }

    // --- G6 ---

    @Test
    void g6_defaultsHaveNoSideEffects() {
        assertThat(Environment.DEFAULT.corpusDirectory()).isNull();
        assertThat(Environment.DEFAULT.release()).isNull();
        assertThat(Environment.DEFAULT.corpusMaxFiles()).isEqualTo(Environment.DEFAULT_CORPUS_MAX_FILES);
    }
}
