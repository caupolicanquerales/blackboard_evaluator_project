package com.capo.ast_extractor;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.body.MethodDeclaration;
import com.github.javaparser.ast.body.Parameter;
import com.github.javaparser.ast.body.TypeDeclaration;

import java.nio.file.Path;
import java.util.List;
import java.util.stream.Collectors;

/**
 * Reads an EXISTING production class: every overload of the target method, plus the fields.
 * The first overload keeps the legacy top-level keys (`method`, `methodSource`) so older
 * readers keep working; `overloads` lists all of them with typed parameters.
 */
final class AstExtractorEngine {

    private final SourceParser parser = new SourceParser();
    private final ObjectMapper mapper;

    AstExtractorEngine(ObjectMapper mapper) {
        this.mapper = mapper;
    }

    ObjectNode extract(Path srcDir, String targetClass, String targetMethod) {
        String simpleName = targetClass.substring(targetClass.lastIndexOf('.') + 1);
        Path file = srcDir.resolve(targetClass.replace('.', '/') + ".java");
        CompilationUnit cu = parser.parse(file, ErrorCode.TARGET_NOT_FOUND, "class " + targetClass);
        TypeDeclaration<?> type = cu.findFirst(TypeDeclaration.class,
                candidate -> candidate.getNameAsString().equals(simpleName))
            .orElseThrow(() -> new ExtractionException(ErrorCode.TARGET_NOT_FOUND,
                "class " + simpleName + " is not declared in " + file));
        List<MethodDeclaration> overloads = type.getMethodsByName(targetMethod);
        if (overloads.isEmpty()) {
            throw new ExtractionException(ErrorCode.METHOD_NOT_FOUND,
                "method " + targetMethod + " is not declared in " + targetClass);
        }
        ObjectNode root = mapper.createObjectNode();
        root.put("status", "ok");
        root.put("class", targetClass);
        root.put("method", overloads.get(0).getSignature().asString());
        root.put("methodSource", overloads.get(0).toString());
        root.put("fields", type.getFields().stream().map(Object::toString).collect(Collectors.joining("\n")));
        root.put("overloadCount", overloads.size());
        ArrayNode all = root.putArray("overloads");
        for (MethodDeclaration overload : overloads) {
            ObjectNode entry = all.addObject();
            entry.put("signature", overload.getSignature().asString());
            entry.put("returns", overload.getTypeAsString());
            entry.put("modifiers", overload.getModifiers().stream()
                .map(modifier -> modifier.getKeyword().asString()).collect(Collectors.joining(" ")));
            ArrayNode parameters = entry.putArray("parameters");
            for (Parameter parameter : overload.getParameters()) {
                ObjectNode node = parameters.addObject();
                node.put("type", parameter.getTypeAsString());
                node.put("name", parameter.getNameAsString());
                node.put("varArgs", parameter.isVarArgs());
            }
            entry.put("methodSource", overload.toString());
        }
        return root;
    }
}
