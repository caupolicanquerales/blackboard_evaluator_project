package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

import java.io.IOException;
import java.net.URISyntaxException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;
import java.util.jar.JarFile;
import java.util.stream.Stream;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** The declaration-first channel, identity totality, per-fragment accounting and corpus replay. */
class DeclarationFirstTest {

    private static final ObjectMapper MAPPER = new ObjectMapper();

    @TempDir
    Path dir;

    private static CoderChangesPayload declarations(String export, String kind, String... texts) {
        return new CoderChangesPayload("t", "ignored.java", export, null, "java", null, null, kind, null, null,
            null, null, null, null, null, null, List.of(texts));
    }

    private Path weave(String export, String kind, String... texts) throws IOException {
        Path file = dir.resolve(export.substring(export.lastIndexOf('.') + 1) + ".java");
        JavaASTWeaver.weave(file, declarations(export, kind, texts));
        return file;
    }

    @Test
    void methodWithGenericsAndModifiers_isMergedWithoutAnyLegacyField() throws IOException {
        Path file = weave("com.x.Util", "class",
            "public static <T extends Comparable<T>> T max(T a, T b) { return a.compareTo(b) >= 0 ? a : b; }");

        assertThat(Files.readString(file)).contains("public static <T extends Comparable<T>> T max(T a, T b)");
    }

    @Test
    void wholeCompilationUnitInFences_mergesImportsAndMembersIntoTheOwner() throws IOException {
        Path file = weave("com.x.Box", "class", "```java\nimport java.util.List;\npublic class Box {\n"
            + "  public int size() { return 0; }\n  List<String> names;\n}\n```");

        String source = Files.readString(file);
        assertThat(source).contains("import java.util.List;").contains("public int size()").contains("names;");
        assertThat(source.split("class Box", -1)).hasSize(2);
    }

    @Test
    void reweave_isIdempotentAndReportsUnchanged() throws IOException {
        String[] texts = {"int a, b;", "static { init(); }", "public void run() { }"};
        Path file = weave("com.x.Job", "class", texts);
        String first = Files.readString(file);

        WeaveResult again = JavaASTWeaver.weave(file, declarations("com.x.Job", "class", texts));

        assertThat(Files.readString(file)).isEqualTo(first);
        assertThat(again.status()).isEqualTo("no_op");
        assertThat(again.changedMembers()).isNotEmpty().allMatch(outcome -> outcome.startsWith("unchanged"));
    }

    @Test
    void changedMethod_isReportedAsReplacedNotDuplicated() throws IOException {
        Path file = weave("com.x.Job", "class", "public int n() { return 1; }");

        WeaveResult result = JavaASTWeaver.weave(file,
            declarations("com.x.Job", "class", "public int n() { return 2; }"));

        assertThat(result.changedMembers()).containsExactly("replaced n()");
        assertThat(Files.readString(file)).contains("return 2;").doesNotContain("return 1;");
    }

    @Test
    void componentAddedToExistingRecord_isNotSilentlyDropped() throws IOException {
        Path file = weave("com.x.Point", "record", "int x");

        WeaveResult result = JavaASTWeaver.weave(file, declarations("com.x.Point", "record", "int x", "int y"));

        assertThat(Files.readString(file)).contains("int x, int y");
        assertThat(result.changedMembers()).contains("unchanged component x", "added component y");
    }

    @Test
    void unparseableDeclaration_failsWithRepairHint() {
        Path file = dir.resolve("Bad.java");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, declarations("com.x.Bad", "class", "public void (")))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.PAYLOAD_INVALID);
                assertThat(ex.hint()).contains("declarations");
            });
    }

    @Test
    void everyJavaParserDeclarationType_hasAnIdentityRule() throws IOException, URISyntaxException {
        Path jar = Path.of(com.github.javaparser.ast.body.BodyDeclaration.class.getProtectionDomain()
            .getCodeSource().getLocation().toURI());
        List<String> missing = new java.util.ArrayList<>();
        try (JarFile jarFile = new JarFile(jar.toFile())) {
            jarFile.stream().map(entry -> entry.getName())
                .filter(name -> name.startsWith("com/github/javaparser/ast/body/") && name.endsWith(".class")
                    && !name.contains("$"))
                .map(name -> name.replace('/', '.').replace(".class", ""))
                .forEach(name -> {
                    try {
                        Class<?> type = Class.forName(name);
                        boolean concrete = !java.lang.reflect.Modifier.isAbstract(type.getModifiers());
                        if (concrete && com.github.javaparser.ast.body.BodyDeclaration.class.isAssignableFrom(type)
                                && !Identity.supportedKinds().contains(type)) {
                            missing.add(name);
                        }
                    } catch (ClassNotFoundException ex) {
                        throw new IllegalStateException(ex);
                    }
                });
        }
        assertThat(missing).as("declaration types without an identity rule").isEmpty();
    }

    static Stream<Path> corpus() throws IOException, URISyntaxException {
        Path root = Path.of(DeclarationFirstTest.class.getResource("/weaver-corpus").toURI());
        try (Stream<Path> files = Files.list(root)) {
            return files.filter(file -> file.toString().endsWith(".json")).sorted().toList().stream();
        }
    }

    @ParameterizedTest
    @MethodSource("corpus")
    void corpusPayload_weavesCleanAndIdempotently(Path sample) throws IOException {
        CoderChangesPayload payload = MAPPER.readValue(sample.toFile(), CoderChangesPayload.class);
        Path file = dir.resolve(payload.targetFile());

        JavaASTWeaver.weave(file, payload);
        String first = Files.readString(file);
        WeaveResult again = JavaASTWeaver.weave(file, payload);

        assertThat(new SyntaxGate().problems(first)).isEmpty();
        assertThat(again.changed()).isFalse();
        assertThat(Files.readString(file)).isEqualTo(first);
    }

    @Test
    void generatedMembers_landExactlyOnce() throws IOException {
        List<String> texts = Arrays.asList("int f1;", "String f2 = \"x\";", "void m1() { }", "int m2(int a) { return a; }",
            "static final int K = 3;", "interface Inner { void go(); }");
        Path file = weave("com.x.Gen", "class", texts.toArray(String[]::new));
        weave("com.x.Gen", "class", texts.toArray(String[]::new));

        String source = Files.readString(file);
        for (String token : List.of("int f1;", "void m1()", "int m2(int a)", "int K = 3", "interface Inner")) {
            assertThat(source.split(java.util.regex.Pattern.quote(token), -1)).as(token).hasSize(2);
        }
    }

    // --- Stage 1 regressions (P1-P5) ---

    private static CoderChangesPayload members(String export, String kind, String method, String body,
            String... members) {
        return new CoderChangesPayload("t", "ignored.java", export, method, "java", null, null, kind,
            List.of(members), null, body, null, null, null, null, null, null);
    }

    private Path given(String name, String source) throws IOException {
        Path file = dir.resolve(name + ".java");
        Files.writeString(file, source);
        return file;
    }

    @Test
    void p1_bareTypeDeclarations_areNestedMembersOfTheOwner() throws IOException {
        Path file = weave("com.x.Host", "class", "public interface Inner { void go(); }",
            "enum Color { RED; Color() { } }");

        String source = Files.readString(file);
        assertThat(new com.github.javaparser.JavaParser().parse(source).getResult().orElseThrow().getTypes())
            .hasSize(1);
        assertThat(source).contains("interface Inner").contains("enum Color");
        assertThat(source.indexOf("interface Inner")).isGreaterThan(source.indexOf("class Host"));
    }

    @Test
    void p1_publicSiblingTopLevelType_isRejected() {
        Path file = dir.resolve("Host.java");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, declarations("com.x.Host", "class",
            "import java.util.List;\npublic class Other { }")))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.PAYLOAD_INVALID);
                assertThat(ex.getMessage()).contains("Other");
            });
        assertThat(file).doesNotExist();
    }

    @Test
    void p2_overloadsWithTheSameErasure_areOneMethod() throws IOException {
        Path raw = given("Raw", "public class Raw { public void f(List l) { } }");
        JavaASTWeaver.weave(raw, members("Raw", "class", "m", "", "public void f(List<String> l) { }"));
        Path generic = given("Gen", "public class Gen { public <T> void f(T a) { } }");
        JavaASTWeaver.weave(generic, members("Gen", "class", "m", "", "public <U> void f(U a) { }"));

        assertThat(Files.readString(raw).split("void f\\(", -1)).hasSize(2);
        assertThat(Files.readString(generic).split("void f\\(", -1)).hasSize(2);
        assertThat(Files.readString(generic)).contains("<U>");
    }

    @Test
    void p3_bodilessRestatement_keepsBodyJavadocAndAnnotations() throws IOException {
        Path file = given("Keep", "public class Keep {\n    /** doc */\n    @Deprecated\n"
            + "    public int n() { return 1; }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file,
            members("Keep", "class", "m", "", "@Override public int n();"));

        String source = Files.readString(file);
        assertThat(source).contains("return 1;").contains("doc").contains("@Deprecated")
            .contains("@Override");
        assertThat(new SyntaxGate().problems(source)).isEmpty();
        assertThat(result.changedMembers()).containsExactly("replaced n()");
    }

    @Test
    void p3_newBodyReplacesOldBody_withoutLosingJavadoc() throws IOException {
        Path file = given("Swap", "public class Swap {\n    /** doc */\n    public int n() { return 1; }\n}\n");

        JavaASTWeaver.weave(file, members("Swap", "class", "m", "", "public int n() { return 2; }"));

        assertThat(Files.readString(file)).contains("return 2;").doesNotContain("return 1;").contains("/** doc */");
    }

    @Test
    void p4_literalWhitespaceChange_isApplied() throws IOException {
        Path file = given("Lit", "public class Lit { String s = \"a  b\"; }");

        WeaveResult result = JavaASTWeaver.weave(file, members("Lit", "class", "m", "", "String s = \"a b\";"));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(Files.readString(file)).contains("\"a b\"").doesNotContain("\"a  b\"");
    }

    @Test
    void p4_layoutOnlyDifference_isStillUnchanged() throws IOException {
        Path file = given("Lay", "public class Lay { public int n() { return 1; } }");

        WeaveResult result = JavaASTWeaver.weave(file,
            members("Lay", "class", "m", "", "public int n() {\n  return 1;\n}"));

        assertThat(result.status()).isEqualTo("no_op");
    }

    @Test
    void p5_kindContradictingOwner_isRefused() throws IOException {
        Path cls = given("Cls", "public class Cls { }");
        Path iface = given("Ifc", "public interface Ifc { }");

        assertThatThrownBy(() -> JavaASTWeaver.weave(cls,
            members("Cls", "interface", "run", "", "int a;")))
            .isInstanceOfSatisfying(WeaveException.class,
                ex -> assertThat(ex.code()).isEqualTo(ErrorCode.PAYLOAD_INVALID));
        assertThatThrownBy(() -> JavaASTWeaver.weave(iface,
            members("Ifc", "class", "run", "System.out.println();")))
            .isInstanceOf(WeaveException.class).hasMessageContaining("interface");
        assertThat(Files.readString(iface)).doesNotContain("run");
    }

    @Test
    void p5_unspecifiedKind_adoptsTheOwnersKind() throws IOException {
        Path iface = given("Ifc2", "public interface Ifc2 { }");

        JavaASTWeaver.weave(iface, members("Ifc2", null, "run", "", "void run();"));

        assertThat(Files.readString(iface)).contains("void run();");
    }
}
