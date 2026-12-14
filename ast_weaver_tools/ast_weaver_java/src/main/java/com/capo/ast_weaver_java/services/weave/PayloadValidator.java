package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Cross-field payload rules, checked before any file I/O. Every violation is collected
 * and reported together as one {@code PAYLOAD_INVALID} failure, so the coder fixes the
 * payload in a single retry.
 */
public final class PayloadValidator {

    private PayloadValidator() {
    }

    public static void validate(CoderChangesPayload payload, Path targetPath) {
        List<String> problems = new ArrayList<>();
        String language = payload.language();
        if (language != null && !language.isBlank() && !"java".equals(language.trim().toLowerCase(Locale.ROOT))) {
            problems.add("language must be 'java' but was '" + language + "'");
        }
        if (payload.targetFile().isBlank()) {
            problems.add("targetFile is blank");
        } else if (!payload.targetFile().trim().endsWith(".java")) {
            problems.add("targetFile must be a .java file: " + payload.targetFile());
        }
        if (payload.method().isBlank()) {
            problems.add("method is blank");
        }
        if (payload.export().isBlank()) {
            problems.add("export is blank");
        } else {
            try {
                PayloadNames.normalizeKind(payload.kind());
                String type = PayloadNames.typePath(payload.export()).get(0);
                PayloadNames.typeParameters(payload.export());
                String fileName = targetPath.getFileName() == null ? "" : targetPath.getFileName().toString();
                if (fileName.endsWith(".java") && !Files.exists(targetPath)
                        && !fileName.substring(0, fileName.length() - ".java".length()).equals(type)) {
                    problems.add("public type '" + type + "' must live in '" + type + ".java', not '"
                        + fileName + "'");
                }
            } catch (RuntimeException ex) {
                problems.add(ex.getMessage());
            }
        }
        if (!problems.isEmpty()) {
            throw new WeaveException(ErrorCode.PAYLOAD_INVALID,
                "Invalid payload: " + String.join("; ", problems));
        }
    }
}
