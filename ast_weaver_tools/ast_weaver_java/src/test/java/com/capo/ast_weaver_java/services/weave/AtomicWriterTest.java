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

import static org.assertj.core.api.Assertions.assertThat;

/** File identity survives a weave: permissions and symlinks; plus the extracted {@link FileStyle}. */
class AtomicWriterTest {

    @TempDir
    Path dir;

    private static CoderChangesPayload addField(String type) {
        return new CoderChangesPayload("t", "x.java", type, "m", "java", null, null, "class",
            List.of("int added;"), null, "", null, null, null, null, null);
    }

    @Test
    @org.junit.jupiter.api.condition.DisabledOnOs(org.junit.jupiter.api.condition.OS.WINDOWS)
    void existingFile_keepsItsPosixPermissions() throws IOException {
        Path file = Files.writeString(dir.resolve("Perm.java"), "public class Perm { }");
        Files.setPosixFilePermissions(file, PosixFilePermissions.fromString("rw-r--r--"));

        JavaASTWeaver.weave(file, addField("Perm"));

        assertThat(Files.readString(file)).contains("int added;");
        assertThat(PosixFilePermissions.toString(Files.getPosixFilePermissions(file))).isEqualTo("rw-r--r--");
    }

    @Test
    @org.junit.jupiter.api.condition.DisabledOnOs(org.junit.jupiter.api.condition.OS.WINDOWS)
    void newFile_isWorldReadableNotOwnerOnly() throws IOException {
        Path file = dir.resolve("Fresh.java");

        JavaASTWeaver.weave(file, addField("Fresh"));

        assertThat(PosixFilePermissions.toString(Files.getPosixFilePermissions(file))).isEqualTo("rw-r--r--");
    }

    @Test
    @org.junit.jupiter.api.condition.DisabledOnOs(org.junit.jupiter.api.condition.OS.WINDOWS)
    void symlinkedTarget_isUpdatedThroughTheLink() throws IOException {
        Path real = Files.writeString(dir.resolve("real.java"), "public class Linked { }");
        Path link = Files.createSymbolicLink(dir.resolve("Linked.java"), real);

        JavaASTWeaver.weave(link, addField("Linked"));

        assertThat(Files.isSymbolicLink(link)).isTrue();
        assertThat(Files.readString(real)).contains("int added;");
    }

    @Test
    void fileStyle_restoresBomAndCrlf() {
        assertThat(FileStyle.restore("a\nb\n", "x\r\ny\r\n")).isEqualTo("a\r\nb\r\n");
        assertThat(FileStyle.restore("a", FileStyle.BOM + "x")).isEqualTo(FileStyle.BOM + "a");
        assertThat(FileStyle.restore("a\n", null)).isEqualTo("a\n");
        assertThat(FileStyle.withoutBom(FileStyle.BOM + "a")).isEqualTo("a");
    }
}
