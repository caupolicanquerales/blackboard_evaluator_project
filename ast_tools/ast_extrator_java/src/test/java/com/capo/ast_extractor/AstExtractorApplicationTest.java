package com.capo.ast_extractor;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.assertj.core.api.Assertions.assertThat;

class AstExtractorApplicationTest {

    private static final ObjectMapper MAPPER = new ObjectMapper();

    @TempDir
    Path dir;

    private String out = "";
    private String err = "";

    private int run(String... args) {
        ByteArrayOutputStream stdout = new ByteArrayOutputStream();
        ByteArrayOutputStream stderr = new ByteArrayOutputStream();
        int code = AstExtractorApplication.execute(args, new PrintStream(stdout, true, StandardCharsets.UTF_8),
            new PrintStream(stderr, true, StandardCharsets.UTF_8));
        out = stdout.toString(StandardCharsets.UTF_8);
        err = stderr.toString(StandardCharsets.UTF_8);
        return code;
    }

    private JsonNode json() throws IOException {
        return MAPPER.readTree(out);
    }

    private Path source(String relative, String content) throws IOException {
        Path file = dir.resolve(relative);
        Files.createDirectories(file.getParent());
        return Files.writeString(file, content);
    }

    // --- extract: existing production class ---

    @Test
    void everyOverloadIsReturnedAndTheFirstKeepsTheLegacyKeys() throws IOException {
        source("com/x/Tax.java", """
            package com.x;
            public class Tax {
                private final double rate = 0.2;
                public double calc(double net) { return net * rate; }
                public double calc(double net, double extra) { return net * rate + extra; }
                public static String calc(String label) { return label; }
            }
            """);

        assertThat(run("-s", dir.toString(), "-t", "com.x.Tax", "-m", "calc")).isZero();

        JsonNode result = json();
        assertThat(result.get("status").asText()).isEqualTo("ok");
        assertThat(result.get("overloadCount").asInt()).isEqualTo(3);
        assertThat(result.get("method").asText()).isEqualTo("calc(double)");
        assertThat(result.get("methodSource").asText()).contains("net * rate");
        assertThat(result.get("fields").asText()).contains("rate");
        assertThat(result.get("overloads")).extracting(node -> node.get("signature").asText())
            .containsExactly("calc(double)", "calc(double, double)", "calc(String)");
        assertThat(result.get("overloads").get(1).get("parameters").get(1).get("name").asText()).isEqualTo("extra");
        assertThat(result.get("overloads").get(2).get("modifiers").asText()).contains("static");
    }

    @Test
    void failuresHaveTypedExitCodesAndJsonOnStdout() throws IOException {
        source("com/x/Tax.java", "package com.x; public class Tax { void a() {} }");
        source("com/x/Broken.java", "package com.x; public class Broken { void x( { }");

        assertThat(run("-s", dir.toString(), "-t", "com.x.Missing", "-m", "a")).isEqualTo(2);
        assertThat(json().get("errorCode").asText()).isEqualTo("TARGET_NOT_FOUND");
        assertThat(run("-s", dir.toString(), "-t", "com.x.Tax", "-m", "nope")).isEqualTo(3);
        assertThat(json().get("errorCode").asText()).isEqualTo("METHOD_NOT_FOUND");
        assertThat(run("-s", dir.toString(), "-t", "com.x.Broken", "-m", "x")).isEqualTo(4);
        assertThat(json().get("errorCode").asText()).isEqualTo("SOURCE_UNPARSEABLE");
        assertThat(json().get("message").asText()).contains("Broken.java");
        assertThat(err).startsWith("ERROR: ").doesNotContain("\tat ");
        run("-s", dir.toString(), "-t", "com.x.Missing", "-m", "a", "--verbose");
        assertThat(err).contains("ExtractionException");
    }

    @Test
    void usageMistakesExitOne() throws IOException {
        assertThat(run()).isEqualTo(1);
        assertThat(run("--bogus", "x")).isEqualTo(1);
        assertThat(run("-s")).isEqualTo(1);
        assertThat(json().get("errorCode").asText()).isEqualTo("USAGE_ERROR");
    }

    // --- contract: greenfield unit, read from its own test as AST ---

    private static final String TEST = """
        package com.x;
        import static org.mockito.Mockito.*;
        class ChanTest {
            Chan shared;
            void a_b_c(Chan injected) {
                // new Chan(999) mentioned in a comment is not a construction
                String note = "Chan.ghost(1) inside a string is not a call";
                Chan chan = new Chan(10, "x");
                Chan other = new Chan();
                int size = chan.size();
                String label = Chan.label("q");
                when(chan.peek()).thenReturn(42);
                chan.push(7);
                verify(chan, times(1)).flush();
                verify(injected).close();
            }
        }
        """;

    @Test
    void theTestContractIsReadFromTheAstNotTheText() throws IOException {
        Path test = source("src/test/java/com/x/ChanTest.java", TEST);

        assertThat(run("--test-file", test.toString(), "--target-type", "com.x.Chan")).isZero();

        JsonNode contract = json();
        assertThat(contract.get("type").asText()).isEqualTo("Chan");
        assertThat(contract.get("constructors")).extracting(JsonNode::toString)
            .containsExactlyInAnyOrder("[\"10\",\"\\\"x\\\"\"]", "[]");
        assertThat(contract.get("static_calls")).extracting(node -> node.get("method").asText())
            .containsExactly("label");
        assertThat(contract.get("calls")).extracting(node -> node.get("method").asText())
            .contains("size", "peek", "push").doesNotContain("ghost");
        JsonNode size = find(contract.get("calls"), "size");
        assertThat(size.get("returns").asText()).isEqualTo("int");
        assertThat(size.get("receiver").asText()).isEqualTo("chan");
        assertThat(find(contract.get("calls"), "peek").get("stubbed_to").asText()).isEqualTo("42");
        assertThat(contract.get("verified")).extracting(JsonNode::asText).containsExactly("flush", "close");
        assertThat(contract.get("usage_lines")).extracting(JsonNode::asText)
            .anyMatch(line -> line.contains("new Chan(10"));
    }

    @Test
    void aTestThatNeverUsesTheTypePinsNothing() throws IOException {
        Path test = source("ChanTest.java", "package x; class ChanTest { void a() { int x = 1; } }");

        assertThat(run("--test-file", test.toString(), "--target-type", "Chan")).isEqualTo(2);
        assertThat(json().get("errorCode").asText()).isEqualTo("TARGET_NOT_FOUND");
        assertThat(run("--test-file", dir.resolve("absent.java").toString(), "--target-type", "Chan")).isEqualTo(2);
    }

    private static JsonNode find(JsonNode calls, String method) {
        for (JsonNode call : calls) {
            if (call.get("method").asText().equals(method)) {
                return call;
            }
        }
        throw new AssertionError("no call " + method);
    }
}
