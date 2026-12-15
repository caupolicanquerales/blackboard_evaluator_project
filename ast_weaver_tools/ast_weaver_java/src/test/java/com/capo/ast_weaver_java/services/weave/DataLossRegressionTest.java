package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.records.OperationSpec;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Stage 1 of the fresh review (N1-N3): no silent data loss, no uncompilable writes.
 * Each test reproduces a problem verified at runtime before the fix.
 */
class DataLossRegressionTest {

    @TempDir
    Path dir;

    private Path given(String name, String source) throws IOException {
        return Files.writeString(dir.resolve(name + ".java"), source);
    }

    private static CoderChangesPayload legacy(String export, String kind, String method, String signature,
            String returns, String body) {
        return new CoderChangesPayload("t", "x.java", export, method, "java", signature, returns, kind,
            null, null, body, null, null, null, null, null, null, null);
    }

    private static CoderChangesPayload ops(String export, OperationSpec... specs) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, "class", null, null, null,
            null, null, null, null, null, null, List.of(specs));
    }

    // --- N1: a new constructor keeps the signature's throws and type parameters ---

    @Test
    void n1_newConstructorWithThrows_keepsTheClause() throws IOException {
        Path file = dir.resolve("Ctor.java");

        WeaveResult result = JavaASTWeaver.weave(file,
            legacy("Ctor", "class", "Ctor", "Ctor() throws java.io.IOException", null, "int x = 0;"));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(Files.readString(file)).contains("throws java.io.IOException");
    }

    @Test
    void n1_newGenericConstructor_keepsItsTypeParameters_andTheGateIsClean() throws IOException {
        Path file = dir.resolve("Gen.java");

        WeaveResult result = JavaASTWeaver.weave(file,
            legacy("Gen", "class", "Gen", "<T> Gen(T value)", null, "Object v = value;"));

        assertThat(result.status()).isEqualTo("applied");
        String woven = Files.readString(file);
        assertThat(woven).contains("<T>").contains("Gen(T value)");
        // before the fix the file referenced an undeclared T and was written anyway
        assertThat(result.warnings()).noneMatch(warning -> warning.contains("cannot find symbol"));
    }

    @Test
    void n1_existingConstructorRestatedWithoutThrows_keepsItsOwn() throws IOException {
        Path file = given("Ctor2", "public class Ctor2 {\n    public Ctor2() throws java.io.IOException {\n    }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file,
            legacy("Ctor2", "class", "Ctor2", "Ctor2()", null, "int x = 0;"));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(Files.readString(file)).contains("throws java.io.IOException");
    }

    // --- N2: a legacy interface payload with a body splices it (default), never drops it ---

    @Test
    void n2_interfaceLegacyBody_becomesADefaultMethod() throws IOException {
        Path file = given("Api", "public interface Api {\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file,
            legacy("Api", "interface", "run", "void run()", null, "System.out.println(1);"));

        assertThat(result.status()).isEqualTo("applied");
        String woven = Files.readString(file);
        assertThat(woven).contains("default void run()").contains("System.out.println(1);");
        assertThat(result.appliedFixups()).anyMatch(fixup -> fixup.contains("[JLS 9.4.3]"));
    }

    @Test
    void n2_interfaceLegacyBody_updatesAnExistingDefaultMethod() throws IOException {
        Path file = given("Api2", "public interface Api2 {\n    default int run() { return 1; }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file,
            legacy("Api2", "interface", "run", "int run()", null, "return 2;"));

        assertThat(result.status()).isEqualTo("applied");
        String woven = Files.readString(file);
        assertThat(woven).contains("return 2;").doesNotContain("return 1;");
    }

    @Test
    void n2_interfaceLegacyWithoutBody_staysAnAbstractSignature() throws IOException {
        Path file = given("Api3", "public interface Api3 {\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file,
            legacy("Api3", "interface", "run", "void run()", null, ""));

        assertThat(result.status()).isEqualTo("applied");
        String woven = Files.readString(file);
        assertThat(woven).contains("void run();").doesNotContain("default");
    }

    @Test
    void n2_interfaceStaticBody_staysStatic() throws IOException {
        Path file = given("Api4", "public interface Api4 {\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file,
            legacy("Api4", "interface", "make", "static Api4 make()", null, "return null;"));

        assertThat(result.status()).isEqualTo("applied");
        String woven = Files.readString(file);
        assertThat(woven).contains("static Api4 make()").contains("return null;").doesNotContain("default");
    }

    // --- N3: removing every variable of a multi-variable field removes the field itself ---

    @Test
    void n3_removeAllVariables_removesTheWholeField() throws IOException {
        Path file = given("Multi", "public class Multi {\n    private int a, b;\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file,
            ops("Multi", new OperationSpec("REMOVE", null, "int a, b", null)));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(result.changedMembers()).contains("removed field a,b");
        assertThat(Files.readString(file)).doesNotContain("int a").doesNotContain("private int ;");
    }

    @Test
    void n3_removeOneVariable_keepsTheRest() throws IOException {
        Path file = given("Multi2", "public class Multi2 {\n    private int a, b;\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file,
            ops("Multi2", new OperationSpec("REMOVE", null, "int a", null)));

        assertThat(result.status()).isEqualTo("applied");
        String woven = Files.readString(file);
        assertThat(woven).contains("private int b;").doesNotContain("int a");
    }
}
