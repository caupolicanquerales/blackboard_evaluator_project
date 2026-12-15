package com.capo.ast_weaver_java.services;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.weave.PayloadException;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class JavaASTWeaverTest {

    private static final String TAX_CALCULATOR = """
        public class TaxCalculator {
            public double calculateTax(double rate) {
                return 0.0;
            }

            public double calculateTax(double rate, double net) {
                throw new UnsupportedOperationException();
            }
        }
        """;

    @TempDir
    Path tempDir;

    @Test
    void weave_singleMethod_replacesBody() throws IOException {
        Path file = givenSource("class Greeter { public String greet() { return \"TODO\"; } }");

        JavaASTWeaver.weave(file, payload("Greeter", "greet", "greet()", "String", null, List.of(),
            "return \"hello\";"));

        assertThat(Files.readString(file)).contains("return \"hello\";").doesNotContain("TODO");
    }

    @Test
    void weave_overloads_selectsMethodMatchingSignature() throws IOException {
        Path file = givenSource(TAX_CALCULATOR);

        JavaASTWeaver.weave(file, payload("TaxCalculator", "calculateTax", "calculateTax(double rate, double net)",
            "double", null, List.of(), "return rate * net;"));

        String result = Files.readString(file);
        assertThat(result).contains("return rate * net;").contains("return 0.0;");
    }

    @Test
    void weave_noOverloadMatchesSignature_createsThatOverload() throws IOException {
        Path file = givenSource(TAX_CALCULATOR);

        JavaASTWeaver.weave(file, payload("TaxCalculator", "calculateTax", "calculateTax(String code)",
            "double", null, List.of(), "return code.length();"));

        String result = Files.readString(file);
        assertThat(result).contains("calculateTax(String code)").contains("return code.length();")
            .contains("return 0.0;").contains("UnsupportedOperationException");
    }

    @Test
    void weave_missingFile_createsClassWithPackageAndMembers() throws IOException {
        Path file = tempDir.resolve("src/main/java/com/example/OpenAccountCommand.java");

        JavaASTWeaver.weave(file, payload("com.example.OpenAccountCommand", "customerId",
            "customerId()", "String",
            List.of("private final String customerId;",
                    "public OpenAccountCommand(String customerId) { this.customerId = customerId; }"),
            "return customerId;"));

        String result = Files.readString(file);
        assertThat(result).contains("package com.example;").contains("public class OpenAccountCommand")
            .contains("this.customerId = customerId")
            .contains("public String customerId()").contains("return customerId;")
            .doesNotContain("public class OpenAccountCommandpublic");
    }

    @Test
    void weave_interfaceKind_createsAbstractSignaturesOnly() throws IOException {
        Path file = tempDir.resolve("src/main/java/com/example/AccountRepository.java");

        JavaASTWeaver.weave(file, payload("com.example.AccountRepository", "findById",
            "findById(String id)", "Account", "interface",
            List.of("Account findById(String id);", "void save(Account account);"), ""));

        String result = Files.readString(file);
        assertThat(result).contains("public interface AccountRepository")
            .contains("Account findById(String id);").contains("void save(Account account);")
            .doesNotContain("throw");
    }

    @Test
    void weave_recordKind_createsComponents() throws IOException {
        Path file = tempDir.resolve("src/main/java/com/example/AccountCreatedEvent.java");

        JavaASTWeaver.weave(file, payload("com.example.AccountCreatedEvent", "accountId",
            "accountId()", "String", "record",
            List.of("String accountId", "String customerId"), ""));

        assertThat(Files.readString(file))
            .contains("public record AccountCreatedEvent(String accountId, String customerId)");
    }

    @Test
    void weave_exceptionKind_extendsRuntimeException() throws IOException {
        Path file = tempDir.resolve("src/main/java/com/example/InvalidTransitionException.java");

        JavaASTWeaver.weave(file, payload("com.example.InvalidTransitionException", "ctor",
            "ctor(String m)", "void", "exception",
            List.of("public InvalidTransitionException(String m) { super(m); }"), ""));

        assertThat(Files.readString(file)).contains("extends RuntimeException")
            .contains("super(m);");
    }

    @Test
    void weave_samePayloadTwice_isIdempotent() throws IOException {
        Path file = tempDir.resolve("src/main/java/com/example/Holder.java");
        CoderChangesPayload command = payload("com.example.Holder", "hold", "hold(String x)", "String",
            List.of("private final String value;"), "return value;");

        JavaASTWeaver.weave(file, command);
        String first = Files.readString(file);
        JavaASTWeaver.weave(file, command);
        String second = Files.readString(file);

        assertThat(countOf(second, "private final String value")).isEqualTo(1);
        assertThat(second).contains("return value;");
        assertThat(first).isNotNull();
    }

    @Test
    void weave_blankSignatureWithOverloads_throwsAmbiguous() throws IOException {
        Path file = givenSource(TAX_CALCULATOR);

        assertThatThrownBy(() -> JavaASTWeaver.weave(file,
            payload("TaxCalculator", "calculateTax", "", "double", null, List.of(), "return 1.0;")))
            .isInstanceOf(PayloadException.class)
            .hasMessageContaining("Ambiguous overload");
    }

    @Test
    void weave_blankBodyOnClass_isRefusedInsteadOfSilentlySucceeding() throws IOException {
        Path file = givenSource(TAX_CALCULATOR);

        assertThatThrownBy(() -> JavaASTWeaver.weave(file,
            payload("TaxCalculator", "calculateTax", "calculateTax(double rate, double net)", "double",
                null, List.of(), "  ")))
            .isInstanceOf(IllegalArgumentException.class)
            .hasMessageContaining("payload body is empty");
        assertThat(Files.readString(file)).isEqualTo(TAX_CALCULATOR);
    }

    @Test
    void weave_invalidBody_throwsAndLeavesFileUnchanged() throws IOException {
        Path file = givenSource(TAX_CALCULATOR);

        assertThatThrownBy(() -> JavaASTWeaver.weave(file,
            payload("TaxCalculator", "calculateTax", "calculateTax(double rate, double net)", "double",
                null, List.of(), "return ??? ;")))
            .isInstanceOf(IllegalArgumentException.class)
            .hasMessageContaining("does not parse");
        assertThat(Files.readString(file)).isEqualTo(TAX_CALCULATOR);
    }

    @Test
    void weave_addsImports_skipsJavaLangAndDuplicates() throws IOException {
        Path file = givenSource("import java.util.List;\npublic class Importer {\n"
            + " public void target() { return; }\n}\n");

        JavaASTWeaver.weave(file, payload("Importer", "target", "target()", "void", null, List.of(),
            "System.gc();", "java.util.List", "java.lang.String", "java.util.Map"));

        String result = Files.readString(file);
        assertThat(countOf(result, "import java.util.List;")).isEqualTo(1);
        assertThat(result).contains("import java.util.Map;").doesNotContain("import java.lang.String;");
    }

    @Test
    void weave_existingFile_preservesSurroundingFormatting() throws IOException {
        String source = """
            public class Formatter {
                // keep-me comment
                public int untouched() {
                    return    42;
                }

                public int target() {
                    return 0;
                }
            }
            """;
        Path file = givenSource(source);

        JavaASTWeaver.weave(file, payload("Formatter", "target", "target()", "int", null, List.of(), "return 7;"));

        String result = Files.readString(file);
        assertThat(result).contains("// keep-me comment").contains("return    42;").contains("return 7;");
    }

    @Test
    void weave_memberMethodAlreadyPresent_replacesSignatureTwinInsteadOfDuplicating() throws IOException {
        Path file = givenSource("""
            public class Ledger {
                public String id() {
                    return "TODO";
                }

                public String post(String ref) {
                    return "stale body";
                }
            }
            """);

        JavaASTWeaver.weave(file, payload("Ledger", "id", "id()", "String", null,
            List.of("public String post(String ref) { return \"fresh body\"; }"), "return \"L\";"));

        String result = Files.readString(file);
        assertThat(result).contains("fresh body").doesNotContain("stale body").doesNotContain("TODO");
        assertThat(Pattern.compile("String post\\(").matcher(result).results().count())
            .as("a retried member with an existing signature replaces, never duplicates")
            .isEqualTo(1);
    }

    @Test
    void weave_recordCompactConstructor_becomesPublic() throws IOException {
        Path file = tempDir.resolve("Sensor.java");
        JavaASTWeaver.weave(file, payload("Sensor", "Sensor", "Sensor(int value)", "void", "record",
            List.of("int value", "Sensor { if (value < 0) throw new IllegalArgumentException(); }"), ""));

        String result = Files.readString(file);
        assertThat(result)
            .contains("public record Sensor(int value)")
            .contains("public Sensor {")
            .doesNotContain("\n    Sensor {");
    }

    @Test
    void weave_recordConstructorPayloadWithBody_createsRealCompact_notDeadVoidMethod()
            throws IOException {
        // 2026-11-16: a payload with method == record name and a guard BODY fell into the
        // METHOD splice (declaresConstructor only recognized ClassOrInterfaceDeclaration):
        // the tool synthesized `public void Sensor(int value) {...}` - legal Java for a
        // method that NEVER runs, so six production records shipped silently dead guards.
        Path file = tempDir.resolve("Sensor.java");
        JavaASTWeaver.weave(file, payload("Sensor", "Sensor", "Sensor(int value)", "void", "record",
            List.of("int value"), "if (value < 0) { throw new IllegalArgumentException(\"value\"); }"));

        String result = Files.readString(file);
        assertThat(result)
            .as("guard must live in a compact constructor that RUNS, not a void method")
            .doesNotContain("public void Sensor(")
            .contains("Sensor {")
            .contains("value < 0");
    }

    @Test
    void weave_recordCanonicalBodyPayload_createsCanonicalConstructor_notBrokenCompact()
            throws IOException {
        // 2026-11-16: the compact wrap fits guard-only bodies; payloads whose body
        // ASSIGNS components (this.x = ...) need the canonical explicit constructor -
        // wrapping them compact produced 'cannot assign a value to final variable'
        // and burned the unit's whole attempt budget on the tool's own mistake.
        Path file = tempDir.resolve("Packet.java");
        JavaASTWeaver.weave(file, payload("Packet", "Packet", "Packet(String id)", "void", "record",
            List.of("String id"), "this.id = java.util.Objects.requireNonNull(id, \"id\");"));

        String result = Files.readString(file);
        assertThat(result)
            .as("component-assigning body must become the canonical constructor")
            .contains("public Packet(String id)")
            .contains("this.id =")
            .doesNotContain("public void Packet(");
    }

    @Test
    void weave_memberTextSpellingVoidMethodLikeTheHolder_bouncesAsPayloadReject()
            throws IOException {
        // The members[] route must reject the dead shape too - attempt-free, with a
        // message that teaches the compact spelling.
        Path file = tempDir.resolve("Sensor.java");
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> JavaASTWeaver.weave(file,
            payload("Sensor", "value", "int value()", "int", "record",
                List.of("int value", "public void Sensor(int value) { if (value < 0) {} }"), "")))
            .isInstanceOf(IllegalArgumentException.class)
            .hasMessageContaining("VOID METHOD");
    }

    @Test
    void weave_recordCompactConstructorAlreadyBare_replacedNotDuplicated() throws IOException {
        Path file = givenSource("""
            package com.acme;

            public record Sensor(int value) {
                Sensor { if (value < 0) throw new IllegalArgumentException(); }
            }
            """);

        JavaASTWeaver.weave(file, payload("com.acme.Sensor", "Sensor", "Sensor(int value)", "void", "record",
            List.of("int value", "Sensor { if (value < 0) throw new IllegalArgumentException(); }"), ""));

        String result = Files.readString(file);
        assertThat(Pattern.compile("(?m)^\\s*(public )?Sensor \\{").matcher(result).results().count())
            .as("the compact constructor is normalized once, never doubled").isEqualTo(1L);
        assertThat(result).contains("public Sensor {");
    }

    @Test
    void weave_nestedRecordMemberTwice_replacesInsteadOfDuplicating() throws IOException {
        Path file = givenSource("""
            package com.acme;

            public class Service {
                public record Result(String ok) { }

                public void run() { }
            }
            """);

        JavaASTWeaver.weave(file, payload("com.acme.Service", "run", "run()", "void", "class",
            List.of("public record Result(String ok) { }"), "{ }"));

        String result = Files.readString(file);
        assertThat(Pattern.compile("record Result").matcher(result).results().count())
            .as("a re-woven nested type replaces its twin").isEqualTo(1L);
    }

    private Path givenSource(String source) throws IOException {
        // the public type must live in the file of its name (a structural javac rule)
        var declared = java.util.regex.Pattern.compile("(?:class|interface|enum|record)\\s+(\\w+)").matcher(source);
        Path file = tempDir.resolve((declared.find() ? declared.group(1) : "Source") + ".java");
        Files.writeString(file, source);
        return file;
    }

    private static CoderChangesPayload payload(String export, String method, String signature, String returns,
            List<String> members, String body) {
        return payload(export, method, signature, returns, null, members, body);
    }

    private static CoderChangesPayload payload(String export, String method, String signature, String returns,
            String kind, List<String> members, String body, String... imports) {
        return new CoderChangesPayload("T-1", "ignored.java", export, method, "java",
            signature, returns, kind, members, List.of(imports), body,
            List.of(), List.of(), "", List.of(), null);
    }

    @Test
    void weave_newController_appliesTypeAndMethodAnnotationsOnce() throws IOException {
        Path file = tempDir.resolve("src/main/java/com/x/IngressPacketController.java");
        Files.createDirectories(file.getParent());

        JavaASTWeaver.weave(file, annotatedPayload("IngressPacketController", "ingress",
            "ingress(IngressPacketDto packet)", "Mono<ResponseEntity<Void>>", "class",
            List.of("public IngressPacketController(IngestTelemetryService service) { }"),
            "return service.ingest(packet.samples()).then(Mono.just(ResponseEntity.accepted().build()));",
            List.of("RestController"), List.of("PostMapping(\"/ingress\")")));

        String once = Files.readString(file);
        assertThat(once).contains("@RestController").contains("@PostMapping(\"/ingress\")");

        JavaASTWeaver.weave(file, annotatedPayload("IngressPacketController", "ingress",
            "ingress(IngressPacketDto packet)", "Mono<ResponseEntity<Void>>", "class",
            List.of("public IngressPacketController(IngestTelemetryService service) { }"),
            "return service.ingest(packet.samples()).then(Mono.just(ResponseEntity.accepted().build()));",
            List.of("RestController"), List.of("PostMapping(\"/ingress\")")));

        String twice = Files.readString(file);
        assertThat(countOf(twice, "@RestController")).isEqualTo(1L);
        assertThat(countOf(twice, "@PostMapping")).isEqualTo(1L);
    }

    @Test
    void weave_fieldMemberWithoutTerminator_stillParses() throws IOException {
        Path file = tempDir.resolve("src/main/java/com/x/Holder.java");
        Files.createDirectories(file.getParent());

        JavaASTWeaver.weave(file, payload("Holder", "value", "value()", "String", "class",
            List.of("private final String name", "public Holder(String name) { this.name = name; }"),
            "return name;"));

        String result = Files.readString(file);
        assertThat(result).contains("private final String name;").contains("return name;");
    }

    @Test
    void weave_annotatedParameter_keepsItOnTheParameter() throws IOException {
        Path file = tempDir.resolve("src/main/java/com/x/Binder.java");
        Files.createDirectories(file.getParent());

        JavaASTWeaver.weave(file, payload("Binder", "bind", "bind(@Valid Request request)", "void", "class",
            List.of(), "// bound"));

        assertThat(Files.readString(file)).contains("bind(@Valid Request request)");
    }

    @Test
    void weave_unparsableMember_namesTheMember() {
        Path file = tempDir.resolve("src/main/java/com/x/Broken.java");
        assertThatThrownBy(() -> {
            try {
                Files.createDirectories(file.getParent());
                JavaASTWeaver.weave(file, payload("Broken", "run", "run()", "void", "class",
                    List.of("private final = ;"), "return;"));
            } catch (IOException io) {
                throw new IllegalStateException(io);
            }
        }).hasMessageContaining("member:");
    }

    private static CoderChangesPayload annotatedPayload(String export, String method, String signature,
            String returns, String kind, List<String> members, String body,
            List<String> annotations, List<String> methodAnnotations) {
        return new CoderChangesPayload("T-1", "ignored.java", export, method, "java",
            signature, returns, kind, members, List.of(), body,
            annotations, methodAnnotations, "", List.of(), null);
    }

    private static long countOf(String text, String token) {
        return text.split(Pattern.quote(token), -1).length - 1L;
    }
}
