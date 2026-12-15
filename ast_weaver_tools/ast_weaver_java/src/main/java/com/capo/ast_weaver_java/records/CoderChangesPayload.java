package com.capo.ast_weaver_java.records;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;
import java.util.Objects;

/**
 * The coder's splice request. Producer-side bookkeeping fields (project, framework,
 * missing, executed) are not modelled: they are ignored on read, never consulted by the
 * weaver. Cross-field rules (file name, language, type/file agreement) live in
 * {@code Preflight}. {@code declarations} is the canonical, declaration-first
 * channel: complete Java text (members, types or a whole compilation unit) that is parsed
 * and merged by identity; {@code operations} adds explicit ADD/PATCH/REPLACE/REMOVE/RENAME
 * steps; {@code method}/{@code signature}/{@code body} remain as the legacy single-method
 * adapter. {@code method} and {@code body} default to empty: the payload only has to populate
 * ONE channel (checked by {@code Preflight}).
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
    @JsonProperty("permits") List<String> permitsTypes,
    List<String> declarations,
    List<OperationSpec> operations
) {

    /** Shape without {@code operations}. */
    public CoderChangesPayload(String id, String targetFile, String export, String method, String language,
            String signature, String returns, String kind, List<String> members, List<String> imports,
            String body, List<String> annotations, List<String> methodAnnotations, String extendsType,
            List<String> implementsTypes, List<String> permitsTypes, List<String> declarations) {
        this(id, targetFile, export, method, language, signature, returns, kind, members, imports, body,
            annotations, methodAnnotations, extendsType, implementsTypes, permitsTypes, declarations, null);
    }

    /** Legacy shape without {@code declarations}. */
    public CoderChangesPayload(String id, String targetFile, String export, String method, String language,
            String signature, String returns, String kind, List<String> members, List<String> imports,
            String body, List<String> annotations, List<String> methodAnnotations, String extendsType,
            List<String> implementsTypes, List<String> permitsTypes) {
        this(id, targetFile, export, method, language, signature, returns, kind, members, imports, body,
            annotations, methodAnnotations, extendsType, implementsTypes, permitsTypes, null, null);
    }

    public CoderChangesPayload {
        Objects.requireNonNull(targetFile, "targetFile is required");
        Objects.requireNonNull(export, "export is required");
        declarations = declarations == null ? List.of() : List.copyOf(declarations);
        operations = operations == null ? List.of() : List.copyOf(operations);
        method = method == null ? "" : method;
        body = body == null ? "" : body;
        imports = imports == null ? List.of() : List.copyOf(imports);
        members = members == null ? List.of() : List.copyOf(members);
        annotations = annotations == null ? List.of() : List.copyOf(annotations);
        methodAnnotations = methodAnnotations == null ? List.of() : List.copyOf(methodAnnotations);
        extendsType = extendsType == null ? "" : extendsType.trim();
        implementsTypes = implementsTypes == null ? List.of() : List.copyOf(implementsTypes);
        permitsTypes = permitsTypes == null ? List.of() : List.copyOf(permitsTypes);
    }
}
