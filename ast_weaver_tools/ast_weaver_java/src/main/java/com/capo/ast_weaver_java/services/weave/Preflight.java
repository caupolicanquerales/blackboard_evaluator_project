package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Every check that needs no file contents, in one stage: cross-field payload rules, kind,
 * coordinates (type path, simple name, type parameters, package) and "is there anything to
 * splice". All violations are collected and reported together as ONE {@code PAYLOAD_INVALID}
 * failure so the coder fixes the payload in a single retry; nothing has touched the disk yet.
 */
public final class Preflight {

    /** What the weave needs to know about where and as what the payload's type is written. */
    public record Coordinates(String kind, List<String> typePath, String simpleTypeName,
            List<String> typeParameters, String packageName) {
    }

    private Preflight() {
    }

    public static Coordinates check(CoderChangesPayload payload, Path targetPath, WeavePolicy policy) {
        List<String> problems = new ArrayList<>();
        if (Files.isDirectory(targetPath)) {
            problems.add("targetFile is a directory, not a .java file: " + targetPath);
        }
        String language = payload.language();
        if (language != null && !language.isBlank() && !"java".equals(language.trim().toLowerCase(Locale.ROOT))) {
            problems.add("language must be 'java' but was '" + language + "'");
        }
        if (payload.targetFile().isBlank()) {
            problems.add("targetFile is blank");
        } else if (!payload.targetFile().trim().endsWith(".java")) {
            problems.add("targetFile must be a .java file: " + payload.targetFile());
        }
        for (int i = 0; i < payload.operations().size(); i++) {
            problems.addAll(Operation.problemsOf(payload.operations().get(i), i));
        }
        returnsAgainstSignature(payload).ifPresent(problems::add);
        String kind = "class";
        List<String> typePath = List.of();
        List<String> typeParameters = List.of();
        String packageName = "";
        if (payload.export().isBlank()) {
            problems.add("export is blank");
        } else {
            try {
                kind = PayloadNames.normalizeKind(payload.kind());
                typePath = PayloadNames.typePath(payload.export(), targetPath, policy);
                typeParameters = PayloadNames.typeParameters(payload.export());
                packageName = PayloadNames.packageOf(payload.export(), targetPath, policy);
                String fileName = targetPath.getFileName() == null ? "" : targetPath.getFileName().toString();
                if (fileName.endsWith(".java") && !Files.exists(targetPath)
                        && !fileName.substring(0, fileName.length() - ".java".length()).equals(typePath.get(0))) {
                    problems.add("public type '" + typePath.get(0) + "' must live in '" + typePath.get(0)
                        + ".java', not '" + fileName + "'");
                }
            } catch (WeaveException ex) {
                problems.add(ex.getMessage());
            }
        }
        if (problems.isEmpty()) {
            requireOneChannel(payload, kind).ifPresent(problems::add);
        }
        if (!problems.isEmpty()) {
            throw new WeaveException(ErrorCode.PAYLOAD_INVALID, "Invalid payload: " + String.join("; ", problems));
        }
        return new Coordinates(kind, typePath, typePath.get(typePath.size() - 1), typeParameters, packageName);
    }

    /**
     * The payload must populate at least ONE input channel: {@code members[]},
     * {@code declarations[]}, {@code operations[]} or the legacy {@code method} + {@code body}
     * (an interface/annotation needs no body: its signature is the content).
     */
    private static java.util.Optional<String> requireOneChannel(CoderChangesPayload payload, String kind) {
        boolean signatureOnly = "interface".equals(kind) || "annotation".equals(kind);
        boolean legacy = !payload.method().isBlank() && (!payload.body().isBlank() || signatureOnly);
        boolean hasMembers = payload.members().stream().anyMatch(text -> text != null && !text.isBlank());
        boolean hasDeclarations = payload.declarations().stream().anyMatch(text -> text != null && !text.isBlank());
        if (legacy || hasMembers || hasDeclarations || !payload.operations().isEmpty()) {
            return java.util.Optional.empty();
        }
        if (!payload.method().isBlank()) {
            return java.util.Optional.of("payload body is empty for kind '" + kind + "': no member and no body:"
                + " nothing would be spliced into '" + payload.method() + "'");
        }
        return java.util.Optional.of("payload carries nothing to splice: populate members[], declarations[],"
            + " operations[] or method + body (blank entries do not count)");
    }

    /** A full signature that spells a return type contradicting {@code returns} is refused, never silently overridden. */
    private static java.util.Optional<String> returnsAgainstSignature(CoderChangesPayload payload) {
        if (payload.returns() == null || payload.returns().isBlank()) {
            return java.util.Optional.empty();
        }
        PayloadParser parser = PayloadParser.standalone();
        try {
            var declared = parser.signatureCallable(payload.signature())
                .filter(com.github.javaparser.ast.body.MethodDeclaration.class::isInstance)
                .map(com.github.javaparser.ast.body.MethodDeclaration.class::cast);
            if (declared.isEmpty()) {
                return java.util.Optional.empty();   // bare signature: nothing to contradict
            }
            var returned = parser.type(payload.returns().trim());
            if (!Identity.sameWithArguments(declared.get().getType(), returned)) {
                return java.util.Optional.of("returns '" + payload.returns().trim() + "' contradicts the return type '"
                    + declared.get().getType().asString() + "' declared in signature '" + payload.signature().trim()
                    + "'");
            }
        } catch (RuntimeException unparseable) {
            return java.util.Optional.empty();   // reported later with the precise parse error
        }
        return java.util.Optional.empty();
    }
}
