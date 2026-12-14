package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import com.github.javaparser.ast.type.Type;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.regex.Pattern;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** Phase 3: AST-based identity, overload, supertype, import and type-path behavior. */
class AstMergeHardeningTest {

    private static final PayloadParser PARSER = WeaveContext.create().parser();

    @TempDir
    Path dir;

    private static CoderChangesPayload payload(String export, String method, String signature, String returns,
            String kind, List<String> members, List<String> imports, String body) {
        return new CoderChangesPayload("t", "ignored.java", export, method, "java", signature, returns, kind,
            members, imports, body, List.of(), List.of(), "", List.of(), List.of());
    }

    private static CoderChangesPayload withSupertypes(String export, String kind, String extendsType,
            List<String> implementsTypes, List<String> permits) {
        return new CoderChangesPayload("t", "ignored.java", export, "run", "java", "run()", "void", kind,
            List.of(), List.of(), "interface".equals(kind) ? "" : "return;", List.of(), List.of(), extendsType,
            implementsTypes, permits);
    }

    private Path source(String name, String content) throws IOException {
        return Files.writeString(dir.resolve(name), content);
    }

    private static Type type(String text) {
        return PARSER.type(text);
    }

    // --- identity ---

    @Test
    void differentQualificationsNeverCollide() {
        assertThat(TypeIdentity.same(type("java.util.List"), type("java.awt.List"))).isFalse();
        assertThat(TypeIdentity.same(type("List"), type("java.util.List"))).isTrue();
        assertThat(TypeIdentity.same(type("Map.Entry<String, Integer>"), type("java.util.Map.Entry<String, Integer>")))
            .isTrue();
        assertThat(TypeIdentity.sameWithArguments(type("Base<A>"), type("Base<B>"))).isFalse();
        assertThat(TypeIdentity.sameWithArguments(type("Base<A>"), type("Base"))).isFalse();
    }

    @Test
    void namesKeepLegalDollarsPathsAndNestedBounds() {
        assertThat(PayloadNames.simpleTypeName("com.x.Foo$Bar")).isEqualTo("Foo$Bar");
        assertThat(PayloadNames.typePath("com.x.Outer.Inner")).containsExactly("Outer", "Inner");
        assertThat(PayloadNames.packageOf("com.x.Outer.Inner", dir.resolve("Outer.java"))).isEqualTo("com.x");
        assertThat(PayloadNames.typeParameters("Box<K, V extends Comparable<Map<K, V>>>"))
            .containsExactly("K", "V extends Comparable<Map<K, V>>");
    }

    @Test
    void typeOnlySignatureSplitsOnTheGrammarNotOnBrackets() {
        assertThat(PARSER.signatureParameters("f(Map<String, List<Integer>>, int)").orElseThrow()).hasSize(2);
        assertThat(TypeListScanner.split("Map<String, Integer> a, int b")).hasSize(2);
        assertThat(TypeListScanner.split("@Size(max = 2 > 1, min = 0) String a, int b")).hasSize(2);
    }

    // --- method splice ---

    @Test
    void commentMentioningThisAssignmentDoesNotMakeACanonicalConstructor() throws IOException {
        Path file = dir.resolve("Sensor.java");

        JavaASTWeaver.weave(file, payload("Sensor", "Sensor", "Sensor(int value)", "void", "record",
            List.of("int value"), List.of(),
            "// this.value = 0;\nString s = \"this.value = 1\";\nif (value < 0) { throw new IllegalArgumentException(); }"));

        assertThat(Files.readString(file)).containsPattern(Pattern.compile("public Sensor \\{"))
            .doesNotContain("public Sensor(int value)");
    }

    @Test
    void bareSignatureWithGenericReturnAndModifiersIsCreatedFaithfully() throws IOException {
        Path file = dir.resolve("Factory.java");

        JavaASTWeaver.weave(file, payload("Factory", "make", "static make(Map<String, Integer> in)",
            "Map<String, Integer>", "class", List.of(), List.of("java.util.Map"), "return in;"));

        assertThat(Files.readString(file))
            .contains("public static Map<String, Integer> make(Map<String, Integer> in)");
    }

    @Test
    void sameSimpleNameDifferentPackageIsANewOverload() throws IOException {
        Path file = source("Svc.java", "public class Svc {\n    public void f(java.util.List a) { }\n}\n");

        JavaASTWeaver.weave(file, payload("Svc", "f", "f(java.awt.List a)", "void", "class", List.of(),
            List.of(), "return;"));

        assertThat(Files.readString(file)).contains("f(java.util.List a)").contains("f(java.awt.List a)");
    }

    @Test
    void erasureClashIsReportedInsteadOfCreatingBothMethods() throws IOException {
        Path file = source("Svc.java", "public class Svc {\n    public void p(java.util.List<String> a) { }\n}\n");
        String before = Files.readString(file);

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, payload("Svc", "p", "p(java.util.List<Integer> a)",
            "void", "class", List.of(), List.of(), "return;")))
            .isInstanceOf(IllegalStateException.class)
            .hasMessageContaining("Erasure clash");
        assertThat(Files.readString(file)).isEqualTo(before);
    }

    @Test
    void implicitSingleOverloadSelectionIsWarned() throws IOException {
        Path file = source("Svc.java", "public class Svc {\n    public void only(int a) { }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, payload("Svc", "only", "", "void", "class", List.of(),
            List.of(), "return;"));

        assertThat(result.warnings()).anyMatch(warning -> warning.contains("no signature given"));
    }

    @Test
    void interfaceOverloadsAreMatchedByParametersAndAnnotatedIndividually() throws IOException {
        Path file = source("Store.java", "public interface Store {\n    void save(A a);\n}\n");
        CoderChangesPayload overload = new CoderChangesPayload("t", "ignored.java", "Store", "save", "java",
            "save(A a, B b)", "void", "interface", List.of(), List.of(), "", List.of(), List.of("Deprecated"),
            "", List.of(), List.of());

        JavaASTWeaver.weave(file, overload);
        JavaASTWeaver.weave(file, overload);

        String result = Files.readString(file);
        assertThat(result).contains("void save(A a);").contains("save(A a, B b);");
        assertThat(result.split("save\\(A a, B b\\)", -1)).hasSize(2);
        assertThat(result.split("@Deprecated", -1)).hasSize(2);
        assertThat(result.indexOf("@Deprecated")).isGreaterThan(result.indexOf("void save(A a);"));
    }

    // --- supertypes ---

    @Test
    void classSuperclassIsReplacedAndTypeArgumentsCount() throws IOException {
        Path file = source("Child.java", "public class Child extends Base<A> implements Marker {\n}\n");

        JavaASTWeaver.weave(file, withSupertypes("Child", "class", "Base<B>", List.of("Other<X>"), List.of()));

        String result = Files.readString(file);
        assertThat(result).contains("extends Base<B>").doesNotContain("Base<A>");
        assertThat(result).contains("implements Marker, Other<X>");
    }

    @Test
    void identicalSupertypesAreANoOp() throws IOException {
        Path file = dir.resolve("Child.java");
        CoderChangesPayload payload = withSupertypes("Child", "class", "Base<A>", List.of("Marker"), List.of());
        JavaASTWeaver.weave(file, payload);

        assertThat(JavaASTWeaver.weave(file, payload).status()).isEqualTo("no_op");
    }

    @Test
    void permitsMakeTheTypeSealed() throws IOException {
        Path file = dir.resolve("Shape.java");

        JavaASTWeaver.weave(file, withSupertypes("Shape", "interface", "", List.of(), List.of("Circle", "Square")));

        assertThat(Files.readString(file)).contains("sealed interface Shape permits Circle, Square");
    }

    // --- imports ---

    @Test
    void importsAreFilteredAndValidatedByGrammar() throws IOException {
        Path file = source("Imp.java", "package com.x;\n\nimport java.util.*;\n\npublic class Imp {\n}\n");

        JavaASTWeaver.weave(file, payload("com.x.Imp", "run", "run()", "void", "class", List.of(),
            List.of("java.lang.String", "java.lang.reflect.Method", "java.util.List", "com.x.Sibling",
                "static java.lang.Math.max", "static java.lang.Math.max", "import java.io.File;"),
            "return;"));

        String result = Files.readString(file);
        assertThat(result).contains("import java.lang.reflect.Method;")
            .contains("import static java.lang.Math.max;").contains("import java.io.File;")
            .doesNotContain("java.lang.String").doesNotContain("import java.util.List;")
            .doesNotContain("com.x.Sibling");
        assertThat(result.split("Math.max", -1)).hasSize(2);
    }

    @Test
    void malformedImportIsAPayloadError() {
        Path file = dir.resolve("Imp.java");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, payload("Imp", "run", "run()", "void", "class",
            List.of(), List.of("not an import!"), "return;")))
            .isInstanceOfSatisfying(WeaveException.class,
                ex -> assertThat(ex.code()).isEqualTo(ErrorCode.PAYLOAD_INVALID))
            .hasMessageContaining("Malformed import");
        assertThat(file).doesNotExist();
    }

    // --- type kinds and paths ---

    @Test
    void annotationTypesAreSupported() throws IOException {
        Path file = dir.resolve("Marker.java");

        JavaASTWeaver.weave(file, payload("Marker", "value", "value()", "String", "annotation",
            List.of("String value();"), List.of(), ""));

        assertThat(Files.readString(file)).contains("@interface Marker").contains("String value();");
    }

    @Test
    void nestedTypePathIsResolvedExactlyAndCreatedWhenMissing() throws IOException {
        Path file = source("Outer.java", "public class Outer {\n    public static class Inner { int kept; }\n}\n");

        JavaASTWeaver.weave(file, payload("Outer.Inner", "run", "run()", "void", "class", List.of(), List.of(),
            "return;"));
        JavaASTWeaver.weave(file, payload("Outer.Deep.Leaf", "run", "run()", "void", "class", List.of(),
            List.of(), "return;"));

        String result = Files.readString(file);
        assertThat(result.split("class Inner", -1)).hasSize(2);
        assertThat(result).contains("int kept;").contains("class Deep").contains("class Leaf");
    }

    // --- rendering fallback visibility ---

    @Test
    void unchangedFullDeclarationKeepsLexicalPreservationButAReshapeWarns() throws IOException {
        Path file = source("Calc.java",
            "public class Calc {\n    // keep me\n    public int twice(int x) { return x; }\n}\n");

        WeaveResult same = JavaASTWeaver.weave(file, payload("Calc", "twice", "public int twice(int x)", "int",
            "class", List.of(), List.of(), "return x * 2;"));
        assertThat(same.warnings()).isEmpty();

        WeaveResult reshaped = JavaASTWeaver.weave(file, payload("Calc", "twice", "public long twice(int x)",
            "long", "class", List.of(), List.of(), "return x * 2L;"));
        assertThat(reshaped.warnings()).anyMatch(warning -> warning.contains("lexical preservation fell back"));
        assertThat(Files.readString(file)).contains("// keep me").contains("public long twice(int x)");
    }
}
