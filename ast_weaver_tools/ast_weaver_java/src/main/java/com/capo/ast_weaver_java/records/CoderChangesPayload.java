package com.capo.ast_weaver_java.records;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;
import java.util.Objects;

/**
 * The coder's splice request. Producer-side bookkeeping fields (project, framework,
 * missing, executed) are not modelled: they are ignored on read, never consulted by the
 * weaver. Cross-field rules (file name, language, type/file agreement) live in
 * {@code PayloadValidator}.
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record CoderChangesPayload(
    String id,
    String targetFile,
    String export,
    String method,
    String language,
    String signature,
    String returns,
    String kind,
    List<String> members,
    List<String> imports,
    String body,
    List<String> annotations,
    List<String> methodAnnotations,
    @JsonProperty("extends") String extendsType,
    @JsonProperty("implements") List<String> implementsTypes,
    @JsonProperty("permits") List<String> permitsTypes
) {

    public CoderChangesPayload {
        Objects.requireNonNull(targetFile, "targetFile is required");
        Objects.requireNonNull(export, "export is required");
        Objects.requireNonNull(method, "method is required");
        Objects.requireNonNull(body, "body is required");
        imports = imports == null ? List.of() : List.copyOf(imports);
        members = members == null ? List.of() : List.copyOf(members);
        annotations = annotations == null ? List.of() : List.copyOf(annotations);
        methodAnnotations = methodAnnotations == null ? List.of() : List.copyOf(methodAnnotations);
        extendsType = extendsType == null ? "" : extendsType.trim();
        implementsTypes = implementsTypes == null ? List.of() : List.copyOf(implementsTypes);
        permitsTypes = permitsTypes == null ? List.of() : List.copyOf(permitsTypes);
    }
}
