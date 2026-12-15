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
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * Stage 2 of the fresh review (N4, N5, N8): one meaning per operation mode on every rung,
 * record components as first-class targets, nested types reachable from REMOVE/RENAME.
 */
class OperationModeSemanticsTest {

    @TempDir
    Path dir;

    private Path given(String name, String source) throws IOException {
        return Files.writeString(dir.resolve(name + ".java"), source);
    }

    private static CoderChangesPayload ops(String export, String kind, OperationSpec... specs) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, kind, null, null, null,
            null, null, null, null, null, null, List.of(specs));
    }

    // --- N4: REPLACE on the compilation-unit rung ---

    @Test
    void n4_replaceUnit_swapsTheOwnersMembersWholesale() throws IOException {
        Path file = given("Swap", "public class Swap {\n    int old() { return 1; }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Swap", "class",
            new OperationSpec("REPLACE", "public class Swap {\n    int fresh() { return 2; }\n}", null, null)));

        assertThat(result.status()).isEqualTo("applied");
        String woven = Files.readString(file);
        assertThat(woven).contains("int fresh()").doesNotContain("old()");
        assertThat(result.changedMembers()).contains("removed old()", "added fresh()");
    }

    @Test
    void n4_replaceUnit_replacesAnExistingSiblingTopLevelType() throws IOException {
        Path file = given("Owner", "public class Owner {\n}\nclass Sibling {\n    int old;\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Owner", "class",
            new OperationSpec("REPLACE", "import java.util.Map;\nclass Sibling {\n    int fresh;\n}", null, null)));

        assertThat(result.status()).isEqualTo("applied");
        String woven = Files.readString(file);
        assertThat(woven).contains("int fresh;").doesNotContain("int old;");
        assertThat(result.changedMembers()).contains("replaced type Sibling");
    }

    @Test
    void n4_patchUnit_mergesAnExistingSiblingAdditively_neverDropsIt() throws IOException {
        Path file = given("Owner", "public class Owner {\n}\nclass Sibling {\n    int old;\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Owner", "class",
            new OperationSpec("PATCH", "import java.util.Map;\nclass Sibling {\n    int fresh;\n}", null, null)));

        assertThat(result.status()).isEqualTo("applied");
        String woven = Files.readString(file);
        assertThat(woven).contains("int old;").contains("int fresh;");
    }

    @Test
    void n4_addUnit_leavesAnExistingSiblingAlone() throws IOException {
        Path file = given("Owner", "public class Owner {\n}\nclass Sibling {\n    int old;\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Owner", "class",
            new OperationSpec("ADD", "import java.util.Map;\nclass Sibling {\n    int fresh;\n}", null, null)));

        String woven = Files.readString(file);
        assertThat(woven).contains("int old;").doesNotContain("int fresh;");
        assertThat(result.changedMembers()).contains("unchanged type Sibling");
    }

    @Test
    void n4_replaceUnit_swapsRecordComponentsWholesale() throws IOException {
        Path file = given("Rec2", "public record Rec2(int x) {\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Rec2", "record",
            new OperationSpec("REPLACE", "public record Rec2(int y) {}", null, null)));

        assertThat(result.status()).isEqualTo("applied");
        String woven = Files.readString(file);
        assertThat(woven).contains("record Rec2(int y)").doesNotContain("int x");
    }

    @Test
    void n4_replaceUnit_refusesAKindChange() throws IOException {
        Path file = given("Swap", "public class Swap {\n}\n");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, ops("Swap", "class",
            new OperationSpec("REPLACE", "public interface Swap {}", null, null))))
            .isInstanceOf(PayloadException.class)
            .hasMessageContaining("REPLACE cannot change 'Swap' from class to interface");
        assertThat(Files.readString(file)).contains("class Swap");
    }

    @Test
    void n4_addOwnerTypeRestatement_leavesTheOwnerAlone() throws IOException {
        Path file = given("Swap", "public class Swap {\n    int keep() { return 1; }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Swap", "class",
            new OperationSpec("ADD", "public class Swap {\n    int extra() { return 3; }\n}", null, null)));

        assertThat(result.status()).isEqualTo("no_op");
        assertThat(Files.readString(file)).doesNotContain("extra()");
        assertThat(result.changedMembers()).contains("unchanged type Swap");
    }

    // --- N5: record components as REMOVE/RENAME/REPLACE targets ---

    @Test
    void n5_removeRecordComponent() throws IOException {
        Path file = given("Rec", "public record Rec(int x, int y) {\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Rec", "record",
            new OperationSpec("REMOVE", null, "int x", null)));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(result.changedMembers()).contains("removed component x");
        String woven = Files.readString(file);
        assertThat(woven).contains("record Rec(int y)").doesNotContain("int x");
    }

    @Test
    void n5_renameRecordComponent() throws IOException {
        Path file = given("Rec", "public record Rec(int x, int y) {\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Rec", "record",
            new OperationSpec("RENAME", null, "int x", "z")));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(result.changedMembers()).contains("renamed component x -> z");
        assertThat(Files.readString(file)).contains("int z").doesNotContain("int x");
    }

    @Test
    void n5_renameRecordComponent_refusesACollision() throws IOException {
        Path file = given("Rec", "public record Rec(int x, int y) {\n}\n");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, ops("Rec", "record",
            new OperationSpec("RENAME", null, "int x", "y"))))
            .isInstanceOf(PayloadException.class)
            .hasMessageContaining("collides");
    }

    @Test
    void n5_removeRecordComponent_typeMismatchIsRefusedPrecisely() throws IOException {
        Path file = given("Rec", "public record Rec(String x) {\n}\n");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, ops("Rec", "record",
            new OperationSpec("REMOVE", null, "int x", null))))
            .isInstanceOf(PayloadException.class)
            .hasMessageContaining("declared as 'String' but the target spells 'int'");
    }

    @Test
    void n5_replaceComponentByFieldShape_swapsItsType() throws IOException {
        Path file = given("Rec", "public record Rec(int x) {\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Rec", "record",
            new OperationSpec("REPLACE", "String x", null, null)));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(result.changedMembers()).contains("replaced component x");
        assertThat(Files.readString(file)).contains("record Rec(String x)");
    }

    // --- N8: nested types reachable from REMOVE/RENAME ---

    @Test
    void n8_removeNestedMember_uniqueMatchActsInTheNestedType() throws IOException {
        Path file = given("Outer", "public class Outer {\n    public static class Inner {\n"
            + "        int gone;\n        int kept;\n    }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Outer", "class",
            new OperationSpec("REMOVE", null, "int gone", null)));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(result.changedMembers()).contains("removed field gone (in Inner)");
        String woven = Files.readString(file);
        assertThat(woven).contains("int kept;").doesNotContain("gone");
    }

    @Test
    void n8_renameNestedMember() throws IOException {
        Path file = given("Outer", "public class Outer {\n    public static class Inner {\n"
            + "        int gone;\n    }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Outer", "class",
            new OperationSpec("RENAME", null, "int gone", "renamed")));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(result.changedMembers()).contains("renamed field gone -> field renamed (in Inner)");
        assertThat(Files.readString(file)).contains("int renamed;");
    }

    @Test
    void n8_removeNestedMember_ambiguousMatchIsRefusedWithTheExportHint() throws IOException {
        Path file = given("Outer", "public class Outer {\n    public static class A {\n        int dup;\n    }\n"
            + "    public static class B {\n        int dup;\n    }\n}\n");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, ops("Outer", "class",
            new OperationSpec("REMOVE", null, "int dup", null))))
            .isInstanceOf(PayloadException.class)
            .hasMessageContaining("ambiguous")
            .hasMessageContaining("A")
            .hasMessageContaining("B");
        assertThat(Files.readString(file)).contains("int dup;");
    }

    @Test
    void n8_removeNestedEnumConstant() throws IOException {
        Path file = given("Outer", "public class Outer {\n    public enum E {\n        RED, GREEN;\n    }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Outer", "class",
            new OperationSpec("REMOVE", null, "GREEN", null)));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(result.changedMembers()).contains("removed enum-const GREEN (in E)");
        String woven = Files.readString(file);
        assertThat(woven).contains("RED").doesNotContain("GREEN");
    }

    @Test
    void n8_absentTarget_stillWarnsAndNamesTheSearchScope() throws IOException {
        Path file = given("Outer", "public class Outer {\n    public static class Inner {\n        int kept;\n    }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Outer", "class",
            new OperationSpec("REMOVE", null, "int nope", null)));

        assertThat(result.status()).isEqualTo("no_op");
        assertThat(result.warnings()).anyMatch(warning -> warning.contains("REMOVE target not found")
            && warning.contains("nested types"));
    }
}
