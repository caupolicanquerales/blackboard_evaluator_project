package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import com.github.javaparser.ast.body.MethodDeclaration;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** One identity, one merger, one pipeline: the legacy payload rides the declaration channel. */
class UnifiedPipelineTest {

    private static final PayloadParser PARSER = PayloadParser.standalone();

    @TempDir
    Path dir;

    private Path given(String name, String source) throws IOException {
        return Files.writeString(dir.resolve(name + ".java"), source);
    }

    private static CoderChangesPayload legacy(String export, String method, String signature, String body) {
        return new CoderChangesPayload("t", "x.java", export, method, "java", signature, "int", "class",
            null, null, body, null, null, null, null, null);
    }

    private static MethodDeclaration method(String text) {
        return PARSER.methodDeclaration(text);
    }

    @Test
    void identity_isOneServiceForTypesCallablesAndMembers() {
        assertThat(Identity.callableKey(method("<T> void f(T a, java.util.List<String> b) { }")))
            .isEqualTo(Identity.callableKey(method("<U> void f(U a, List b) { }")));
        assertThat(Identity.typeKey(PARSER.type("java.util.Map<String, List<Integer>>")))
            .isEqualTo("Map<String,List<Integer>>");
        assertThat(Identity.sameMember(method("int f(int a) { return a; }"), method("int f(int b);"))).isTrue();
    }

    @Test
    void policies_decideHowMuchOfTheTwinSurvives() {
        for (NodeMerger.Policy policy : NodeMerger.Policy.values()) {
            var host = PARSER.typeDeclaration("class Host { public int n() { return 1; } }");
            MethodDeclaration twin = host.getMethodsByName("n").get(0);
            MethodDeclaration incoming = method("public int n() { return 2; }");

            NodeMerger.merge(twin, incoming, policy, PARSER, new ArrayList<>(), warning -> { });

            boolean replacedBody = host.getMethodsByName("n").get(0).getBody().orElseThrow().toString().contains("2");
            assertThat(replacedBody).as(policy.name()).isEqualTo(policy != NodeMerger.Policy.KEEP_EXISTING_BODY);
        }
    }

    @Test
    void legacy_signatureNameMismatch_isRejected() throws IOException {
        Path file = given("Svc", "public class Svc { public int run() { return 1; } }");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, legacy("Svc", "run", "other()", "return 2;")))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.PAYLOAD_INVALID);
                assertThat(ex.hint()).contains("agree");
            });
        assertThat(Files.readString(file)).contains("return 1;");
    }

    @Test
    void legacy_bareSignature_carriesEveryModifierKeyword() throws IOException {
        Path file = given("Mod", "public class Mod { public int run() { return 1; } }");

        JavaASTWeaver.weave(file, legacy("Mod", "run", "private static final synchronized strictfp run()", "return 2;"));

        String source = Files.readString(file);
        assertThat(source).contains("private static final synchronized strictfp int run()").contains("return 2;");
        assertThat(source).doesNotContain("public int run");
    }

    @Test
    void legacy_unstatedParts_surviveFromTheExistingMethod() throws IOException {
        Path file = given("Keep", "public class Keep {\n    @Deprecated\n    protected int run() { return 1; }\n}\n");

        JavaASTWeaver.weave(file, legacy("Keep", "run", "run()", "return 2;"));

        assertThat(Files.readString(file)).contains("@Deprecated").contains("protected int run()")
            .contains("return 2;");
    }

    @Test
    void legacy_outcomesAreAccountedLikeDeclarations() throws IOException {
        Path file = given("Acc", "public class Acc { }");

        WeaveResult first = JavaASTWeaver.weave(file, legacy("Acc", "run", "int run()", "return 1;"));
        WeaveResult again = JavaASTWeaver.weave(file, legacy("Acc", "run", "int run()", "return 1;"));

        assertThat(first.changedMembers()).containsExactly("added run()");
        assertThat(again.status()).isEqualTo("no_op");
        assertThat(again.changedMembers()).containsExactly("unchanged run()");
    }
}
