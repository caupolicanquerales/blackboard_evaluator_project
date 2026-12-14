package com.capo.ast_extractor;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.Node;
import com.github.javaparser.ast.body.Parameter;
import com.github.javaparser.ast.body.VariableDeclarator;
import com.github.javaparser.ast.expr.Expression;
import com.github.javaparser.ast.expr.MethodCallExpr;
import com.github.javaparser.ast.expr.NameExpr;
import com.github.javaparser.ast.expr.ObjectCreationExpr;

import java.nio.file.Files;
import java.nio.file.Path;
import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Optional;
import java.util.Set;

/**
 * The API a brand-new unit must implement, read from its own test as AST: constructions,
 * static and instance calls on the unit's type, stubbed returns, verified interactions - the
 * facts a coder would otherwise guess. Nothing is matched on text: a mention inside a comment
 * or a string literal is not a call.
 */
final class TestContractEngine {

    private static final int MAX_FACTS = 20;
    private static final int MAX_ARGS = 8;
    private static final int MAX_USAGE_LINES = 40;
    private static final int TEXT_LIMIT = 80;
    private static final Set<String> STUB_TERMINALS = Set.of("thenReturn", "willReturn", "doReturn");
    private static final Set<String> STUB_OPENERS = Set.of("when", "given");

    private final SourceParser parser = new SourceParser();
    private final ObjectMapper mapper;

    TestContractEngine(ObjectMapper mapper) {
        this.mapper = mapper;
    }

    ObjectNode extract(Path testFile, String targetType) {
        String simple = targetType.substring(targetType.lastIndexOf('.') + 1);
        CompilationUnit cu = parser.parse(testFile, ErrorCode.TARGET_NOT_FOUND, "test file");
        Set<String> variables = variablesOf(cu, simple);

        List<List<String>> constructors = new ArrayList<>();
        for (ObjectCreationExpr creation : cu.findAll(ObjectCreationExpr.class)) {
            if (creation.getType().getNameAsString().equals(simple)) {
                addOnce(constructors, argsOf(creation.getArguments()));
            }
        }
        ArrayNode staticCalls = mapper.createArrayNode();
        ArrayNode calls = mapper.createArrayNode();
        Set<String> verified = new LinkedHashSet<>();
        for (MethodCallExpr call : cu.findAll(MethodCallExpr.class)) {
            Optional<Expression> scope = call.getScope();
            if (scope.isEmpty()) {
                continue;
            }
            if (scope.get() instanceof NameExpr name) {
                if (name.getNameAsString().equals(simple) && startsLower(call.getNameAsString())) {
                    addOnce(staticCalls, factOf(null, call));
                } else if (variables.contains(name.getNameAsString())) {
                    ObjectNode fact = factOf(name.getNameAsString(), call);
                    returnsOf(call).ifPresent(type -> fact.put("returns", type));
                    stubOf(call).ifPresent(value -> fact.put("stubbed_to", value));
                    addOnce(calls, fact);
                }
            } else if (scope.get() instanceof MethodCallExpr verify && isVerificationOf(verify, variables)
                    && startsLower(call.getNameAsString())) {
                verified.add(call.getNameAsString());
            }
        }
        List<String> usage = usageLines(cu, simple, variables);
        if (constructors.isEmpty() && staticCalls.isEmpty() && calls.isEmpty() && verified.isEmpty()
                && usage.isEmpty()) {
            throw new ExtractionException(ErrorCode.TARGET_NOT_FOUND,
                "the test does not construct, call or stub " + simple);
        }
        ObjectNode root = mapper.createObjectNode();
        root.put("status", "ok");
        root.put("type", simple);
        ArrayNode constructorNodes = root.putArray("constructors");
        constructors.stream().limit(MAX_FACTS).forEach(args -> {
            ArrayNode node = constructorNodes.addArray();
            args.forEach(node::add);
        });
        root.set("static_calls", limited(staticCalls));
        root.set("calls", limited(calls));
        ArrayNode verifiedNode = root.putArray("verified");
        verified.stream().limit(MAX_FACTS).forEach(verifiedNode::add);
        ArrayNode usageNode = root.putArray("usage_lines");
        usage.stream().limit(MAX_USAGE_LINES).forEach(usageNode::add);
        return root;
    }

    /** Names of variables, parameters and fields declared with the unit's type. */
    private static Set<String> variablesOf(CompilationUnit cu, String simple) {
        Set<String> names = new LinkedHashSet<>();
        for (VariableDeclarator variable : cu.findAll(VariableDeclarator.class)) {
            if (variable.getType().isClassOrInterfaceType()
                    && variable.getType().asClassOrInterfaceType().getNameAsString().equals(simple)) {
                names.add(variable.getNameAsString());
            }
        }
        for (Parameter parameter : cu.findAll(Parameter.class)) {
            if (parameter.getType().isClassOrInterfaceType()
                    && parameter.getType().asClassOrInterfaceType().getNameAsString().equals(simple)) {
                names.add(parameter.getNameAsString());
            }
        }
        return names;
    }

    private ObjectNode factOf(String receiver, MethodCallExpr call) {
        ObjectNode fact = mapper.createObjectNode();
        if (receiver != null) {
            fact.put("receiver", receiver);
        }
        fact.put("method", call.getNameAsString());
        ArrayNode args = fact.putArray("args");
        argsOf(call.getArguments()).forEach(args::add);
        return fact;
    }

    /** The declared type of the variable this call initializes (`String s = unit.name();`), if explicit. */
    private static Optional<String> returnsOf(MethodCallExpr call) {
        return call.getParentNode()
            .filter(VariableDeclarator.class::isInstance)
            .map(VariableDeclarator.class::cast)
            .filter(variable -> variable.getInitializer().map(init -> init == call).orElse(false))
            .filter(variable -> !variable.getType().isVarType())
            .map(variable -> variable.getTypeAsString());
    }

    /** `when(unit.m()).thenReturn(x)` / `given(unit.m()).willReturn(x)`: the stubbed value. */
    private static Optional<String> stubOf(MethodCallExpr call) {
        Optional<Node> opener = call.getParentNode();
        if (opener.isEmpty() || !(opener.get() instanceof MethodCallExpr when)
                || !STUB_OPENERS.contains(when.getNameAsString())) {
            return Optional.empty();
        }
        return when.getParentNode()
            .filter(MethodCallExpr.class::isInstance)
            .map(MethodCallExpr.class::cast)
            .filter(terminal -> STUB_TERMINALS.contains(terminal.getNameAsString())
                && terminal.getScope().map(scope -> scope == when).orElse(false)
                && !terminal.getArguments().isEmpty())
            .map(terminal -> clip(terminal.getArgument(0).toString()));
    }

    /** `verify(unit)` / `verify(unit, times(1))` as the scope of the verified call. */
    private static boolean isVerificationOf(MethodCallExpr verify, Set<String> variables) {
        return verify.getNameAsString().startsWith("verify") && !verify.getArguments().isEmpty()
            && verify.getArgument(0) instanceof NameExpr name && variables.contains(name.getNameAsString());
    }

    private static List<String> usageLines(CompilationUnit cu, String simple, Set<String> variables) {
        List<String> lines = new ArrayList<>();
        Set<String> tokens = new LinkedHashSet<>(variables);
        tokens.add(simple);
        for (String raw : cu.toString().split("\n")) {
            String line = raw.strip();
            if (line.isEmpty() || line.startsWith("import ") || line.startsWith("package ")
                    || line.startsWith("//") || line.startsWith("*") || line.startsWith("/*")) {
                continue;
            }
            if (tokens.stream().anyMatch(token -> containsWord(line, token))) {
                lines.add(line.length() > 160 ? line.substring(0, 160) : line);
            }
        }
        return lines;
    }

    private static boolean containsWord(String line, String word) {
        int from = 0;
        while ((from = line.indexOf(word, from)) >= 0) {
            boolean left = from == 0 || !Character.isJavaIdentifierPart(line.charAt(from - 1));
            int end = from + word.length();
            boolean right = end >= line.length() || !Character.isJavaIdentifierPart(line.charAt(end));
            if (left && right) {
                return true;
            }
            from = end;
        }
        return false;
    }

    private static List<String> argsOf(List<Expression> arguments) {
        List<String> out = new ArrayList<>();
        for (Expression argument : arguments) {
            if (out.size() == MAX_ARGS) {
                break;
            }
            out.add(clip(argument.toString()));
        }
        return out;
    }

    private static String clip(String text) {
        String flat = text.replaceAll("\\s+", " ");
        return flat.length() > TEXT_LIMIT ? flat.substring(0, TEXT_LIMIT) : flat;
    }

    private static boolean startsLower(String name) {
        return !name.isEmpty() && Character.isLowerCase(name.charAt(0));
    }

    private static <T> void addOnce(List<T> list, T value) {
        if (!list.contains(value)) {
            list.add(value);
        }
    }

    private static void addOnce(ArrayNode array, ObjectNode value) {
        for (var existing : array) {
            if (existing.equals(value)) {
                return;
            }
        }
        array.add(value);
    }

    private static ArrayNode limited(ArrayNode array) {
        while (array.size() > MAX_FACTS) {
            array.remove(array.size() - 1);
        }
        return array;
    }

    /** Reads the file once: callers that only need existence use this to fail early with IO_ERROR. */
    static void requireReadable(Path file) {
        if (!Files.isRegularFile(file)) {
            throw new ExtractionException(ErrorCode.TARGET_NOT_FOUND, "test file not found: " + file);
        }
        try {
            Files.readAllBytes(file);
        } catch (IOException ex) {
            throw new ExtractionException(ErrorCode.IO_ERROR, "cannot read " + file, ex);
        }
    }
}
