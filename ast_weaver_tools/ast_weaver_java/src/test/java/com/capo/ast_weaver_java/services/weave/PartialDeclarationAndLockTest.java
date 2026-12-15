package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** Stage 1 regressions: lock hang (R1), partial declarations (R2, R3, G1), baseline-aware gate (R4, G3). */
class PartialDeclarationAndLockTest {

    @TempDir
    Path dir;

    private Path given(String name, String source) throws IOException {
        return Files.writeString(dir.resolve(name + ".java"), source);
    }

    private static CoderChangesPayload members(String export, String kind, String... members) {
        return new CoderChangesPayload("t", "x.java", export, "m", "java", null, null, kind, List.of(members),
            null, "", null, null, null, null, null);
    }

    private String weave(String name, String source, String... members) throws IOException {
        Path file = given(name, source);
        JavaASTWeaver.weave(file, members(name, "class", members));
        return Files.readString(file);
    }

    // --- R1 ---

    @Test
    @Timeout(20)
    void r1_staleMarkedLockFile_isReclaimedInsteadOfSpinning() throws IOException {
        Path file = dir.resolve("Stale.java");
        Path lock = SourceFiles.lockFileFor(Environment.DEFAULT.preparedLockDirectory(),
            AtomicWriter.realTarget(file));
        Files.write(lock, new byte[] {1});
        try {
            JavaASTWeaver.weave(file, members("Stale", "class", "int a;"));

            assertThat(Files.readString(file)).contains("int a;");
        } finally {
            Files.deleteIfExists(lock);
        }
    }

    @Test
    @Timeout(20)
    void r1_contendedLock_failsFastWithIoError() throws Exception {
        Path file = dir.resolve("Busy.java");
        CountDownLatch holding = new CountDownLatch(1);
        CountDownLatch release = new CountDownLatch(1);
        Thread holder = new Thread(() -> {
            try {
                SourceFiles.withLock(file, () -> {
                    holding.countDown();
                    try {
                        release.await(15, TimeUnit.SECONDS);
                    } catch (InterruptedException ignored) {
                        Thread.currentThread().interrupt();
                    }
                });
            } catch (IOException ignored) {
                // the holder only keeps the lock
            }
        });
        holder.start();
        assertThat(holding.await(5, TimeUnit.SECONDS)).isTrue();
        try {
            long started = System.nanoTime();

            assertThatThrownBy(() -> SourceFiles.withLock(file, 300, () -> { }))
                .isInstanceOfSatisfying(WeaveException.class, ex -> {
                    assertThat(ex.code()).isEqualTo(ErrorCode.IO_ERROR);
                    assertThat(ex.getMessage()).contains("Timed out");
                });
            assertThat(TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - started)).isLessThan(5_000);
        } finally {
            release.countDown();
            holder.join();
        }
    }

    // --- R2 / G1: explicit attributes win, absent ones survive ---

    @Test
    void r2_restatedMethod_keepsStaticAndExistingVisibility() throws IOException {
        String source = weave("Keep", "public class Keep { protected static final int n() { return 1; } }",
            "int n() { return 2; }");

        assertThat(source).contains("protected static final int n()").contains("return 2;");
    }

    @Test
    void r2_restatedConstructor_keepsPrivate() throws IOException {
        String source = weave("Ctor", "public class Ctor { private Ctor() { } }", "Ctor() { int z = 1; }");

        assertThat(source).contains("private Ctor()").doesNotContain("public Ctor()").contains("int z = 1;");
    }

    @Test
    void r2_explicitVisibilityReplacesAndExplicitStaticIsAdded() throws IOException {
        String source = weave("Expl", "public class Expl { private int n() { return 1; } }",
            "public static int n() { return 1; }");

        assertThat(source).contains("public static int n()").doesNotContain("private int n");
    }

    @Test
    void g1_defaultVisibilityIsACreationRule() throws IOException {
        String created = weave("New", "public class New { }", "int n() { return 1; }");
        Path iface = given("Api", "public interface Api { }");
        JavaASTWeaver.weave(iface, members("Api", "interface", "int size();"));

        assertThat(created).contains("public int n()");
        assertThat(Files.readString(iface)).contains("int size();").doesNotContain("public int size");
    }

    @Test
    void g1_policyKeepDisablesTheCreationDefault() throws IOException {
        Path file = given("Pol", "public class Pol { }");

        JavaASTWeaver.weave(file, members("Pol", "class", "int n() { return 1; }"),
            new WeaveOptions(null, false, new WeavePolicy(false, null)));

        assertThat(Files.readString(file)).contains("int n()").doesNotContain("public int n()");
    }

    @Test
    void g1_absentThrowsAndTypeParameters_survive() throws IOException {
        String source = weave("Thr",
            "public class Thr { public <T> T f(T a) throws java.io.IOException { return a; } }",
            "public <T> T f(T a) { return null; }");

        assertThat(source).contains("throws java.io.IOException").contains("return null;");
    }

    // --- R3 ---

    @Test
    void r3_restatedField_keepsItsInitializer() throws IOException {
        String source = weave("Fld", "public class Fld { private int a = 5; }", "private int a;");

        assertThat(source).contains("private int a = 5;");
    }

    @Test
    void r3_explicitInitializerReplaces_andOtherVariablesSurvive() throws IOException {
        String replaced = weave("Fld2", "public class Fld2 { private int a = 5; }", "private int a = 7;");
        String multi = weave("Fld3", "public class Fld3 { int a = 1, b = 2; }", "int a = 9;");

        assertThat(replaced).contains("a = 7").doesNotContain("a = 5");
        assertThat(multi).contains("a = 9").contains("b = 2");
    }

    @Test
    void r3_restatingAFieldWithoutChangesIsANoOp() throws IOException {
        Path file = given("Same", "public class Same { private int a = 5; }");

        WeaveResult result = JavaASTWeaver.weave(file, members("Same", "class", "private int a;"));

        assertThat(result.status()).isEqualTo("no_op");
    }

    // --- R4 / G3 ---

    @Test
    void r4_preExistingStructuralError_isAWarningNotABlocker() throws IOException {
        Path file = given("Old", "public class Old { int a; int a; }");

        WeaveResult result = JavaASTWeaver.weave(file, members("Old", "class", "int b;"));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(Files.readString(file)).contains("int b;");
        assertThat(result.warnings()).anyMatch(w -> w.startsWith("pre-existing structural error")
            && w.contains("already defined"));
    }

    @Test
    void r4_newlyIntroducedError_stillFailsEvenNextToOldOnes() throws IOException {
        Path file = given("Mixed", "public class Mixed { int a; int a; }");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, members("Mixed", "class", "public void f();")))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.GATE_FAILED);
                assertThat(ex.diagnostics()).hasSize(1).allMatch(line -> line.contains("missing method body"));
            });
        assertThat(Files.readString(file)).isEqualTo("public class Mixed { int a; int a; }");
    }

    @Test
    void r4_aSecondCopyOfAnExistingErrorKind_isNewlyIntroduced() throws IOException {
        Path file = given("Twice", "public class Twice { int a; int a; }");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, new CoderChangesPayload("t", "x.java", "Twice", "m", "java",
            null, null, "class", null, null, "", null, null, null, null, null,
            List.of("class Dup { int z; int z; }"))))
            .isInstanceOf(WeaveException.class);
    }
}
