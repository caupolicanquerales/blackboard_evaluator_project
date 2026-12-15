package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.github.javaparser.ast.Modifier;
import com.github.javaparser.ast.Node;
import com.github.javaparser.ast.NodeList;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.CallableDeclaration;
import com.github.javaparser.ast.body.ClassOrInterfaceDeclaration;
import com.github.javaparser.ast.body.CompactConstructorDeclaration;
import com.github.javaparser.ast.body.ConstructorDeclaration;
import com.github.javaparser.ast.body.MethodDeclaration;
import com.github.javaparser.ast.body.Parameter;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.expr.AssignExpr;
import com.github.javaparser.ast.stmt.BlockStmt;
import com.github.javaparser.ast.expr.FieldAccessExpr;
import com.github.javaparser.ast.expr.ThisExpr;
import com.github.javaparser.ast.type.TypeParameter;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.Set;

/**
 * Compatibility adapter for the legacy single-method payload ({@code method}, {@code signature},
 * {@code returns}, {@code body}, {@code methodAnnotations}): it reads what the payload means,
 * synthesizes ONE canonical declaration string and hands it to {@link DeclarationWeaver}, so
 * the legacy channel shares the identity, merge and fixup machinery with {@code declarations}.
 * It decides nothing about HOW the declaration lands: the twin lookup (by erasure) and the
 * policy live in {@link Identity} and {@link NodeMerger}.
 *
 * <p>The existing method/constructor is the base of the declaration (so what the payload does
 * not state - visibility, return type, annotations - survives); the payload's signature
 * overlays it, carrying EVERY modifier keyword it spells.
 */
public final class LegacyPayloadAdapter {

    private static final List<Modifier.Keyword> VISIBILITY =
        List.of(Modifier.Keyword.PUBLIC, Modifier.Keyword.PROTECTED, Modifier.Keyword.PRIVATE);

    private LegacyPayloadAdapter() {
    }

    /** The declaration text the payload stands for; empty when it carries nothing to splice. */
    public static Optional<String> declarationOf(WeaveContext ctx, TypeDeclaration<?> owner,
            CoderChangesPayload payload, String kind) {
        PayloadParser parser = ctx.parser();
        requireNameAgreement(parser, payload);
        if ("interface".equals(kind)) {
            Optional<MethodDeclaration> base = interfaceMethod(ctx, owner, payload);
            if (base.isEmpty()) {
                return Optional.empty();
            }
            MethodDeclaration method = base.get();
            // the signature's explicit modifiers survive here too (a 'static' interface method
            // must not become 'default' once the body is spliced), as on the class path
            parser.signatureCallable(payload.signature()).ifPresent(declared -> overlay(method, declared));
            AnnotationWeaver.applyAll(method, payload.methodAnnotations(), parser);
            if (payload.body().isBlank()) {
                return Optional.of(method.toString());
            }
            // A body on an interface method is a default (or static/private) method: splice it
            // verbatim and let SemanticFixups add 'default' (JLS 9.4.3). Dropping it silently
            // turned the payload into an abstract signature or a no-op (N2).
            parser.body(payload.body());   // validates the text; the weave keeps it verbatim
            return Optional.of(compose(headerOf(method), payload.body(), indentUnit(ctx)));
        }
        if ("annotation".equals(kind) || payload.body().isBlank()) {
            return Optional.empty();
        }
        BodyDeclaration<?> node;
        if (declaresConstructor(payload.method(), owner)) {
            node = constructor(parser, owner, payload);
        } else {
            parser.body(payload.body());   // validates the text; the weave keeps it verbatim
            node = method(ctx, owner, payload);
        }
        AnnotationWeaver.applyAll(node, payload.methodAnnotations(), parser);
        return Optional.of(compose(headerOf(node), payload.body(), indentUnit(ctx)));
    }

    /**
     * D7: the indent unit the target file itself uses: a tab when its indented lines are tab-led, else the
     * smallest space indent it uses (javadoc continuation lines excluded). Four spaces when there is no
     * evidence, as for a new file.
     */
    static String indentUnit(WeaveContext ctx) {
        return ctx.snapshot().map(snapshot -> indentUnitOf(snapshot.source)).orElse(INDENT_UNIT);
    }

    static String indentUnitOf(String source) {
        int tabLed = 0;
        List<Integer> spaceLed = new ArrayList<>();
        for (String line : source.split("\\R")) {
            if (line.isBlank()) {
                continue;
            }
            if (line.startsWith("\t")) {
                tabLed++;
            }
            String stripped = line.strip();
            int spaces = line.length() - line.stripLeading().length();
            if (spaces > 0 && line.charAt(0) == ' ' && !stripped.startsWith("*") && !stripped.startsWith("/")) {
                spaceLed.add(spaces);
            }
        }
        if (tabLed > spaceLed.size()) {
            return "\t";
        }
        int smallest = spaceLed.stream().min(Integer::compare).orElse(INDENT_UNIT.length());
        return " ".repeat(smallest < 2 || smallest > 8 ? INDENT_UNIT.length() : smallest);
    }

    /**
     * The declaration with its body, one indent level deeper than the header. A body whose least
     * indented code line sits at column 0 (the usual shape of a payload body) is shifted one unit
     * (D3), so the woven method reads as a block rather than flush with its signature. Text-block
     * lines are never shifted: their whitespace is the literal's value (D2).
     */
    private static String compose(String header, String body, String unit) {
        return header + " {\n" + deeperIfFlush(body, unit) + "\n}";
    }

    private static final String INDENT_UNIT = "    ";

    private static String deeperIfFlush(String body, String unit) {
        String[] lines = body.split("\\R", -1);
        Set<Integer> literal = TextBlocks.protectedLines(body);
        int least = Integer.MAX_VALUE;
        for (int i = 0; i < lines.length; i++) {
            if (!lines[i].isBlank() && !literal.contains(i)) {
                least = Math.min(least, leadingWhitespace(lines[i]));
            }
        }
        if (least != 0) {
            return body;
        }
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < lines.length; i++) {
            boolean keep = lines[i].isBlank() || literal.contains(i);
            out.append(keep ? lines[i] : unit + lines[i]);
            if (i < lines.length - 1) {
                out.append('\n');
            }
        }
        return out.toString();
    }

    private static int leadingWhitespace(String line) {
        int count = 0;
        while (count < line.length() && (line.charAt(count) == ' ' || line.charAt(count) == '\t')) {
            count++;
        }
        return count;
    }

    /**
     * The declaration without its body. The body is appended verbatim by the caller: printing it
     * through the AST would re-lay out the statements and move or drop the payload's comments.
     */
    private static String headerOf(BodyDeclaration<?> node) {
        if (node instanceof MethodDeclaration method) {
            method.setBody(new BlockStmt());
        } else if (node instanceof ConstructorDeclaration constructor) {
            constructor.setBody(new BlockStmt());
        } else if (node instanceof CompactConstructorDeclaration compact) {
            compact.setBody(new BlockStmt());
        }
        String text = node.toString();
        int open = text.lastIndexOf('{');
        return open < 0 ? text : text.substring(0, open).stripTrailing();
    }

    /** A signature that declares another name than {@code method} is a contradiction, never a guess. */
    private static void requireNameAgreement(PayloadParser parser, CoderChangesPayload payload) {
        parser.signatureCallable(payload.signature()).ifPresent(declared -> {
            if (!declared.getNameAsString().equals(payload.method().trim())) {
                throw new PayloadException("signature declares '" + declared.getNameAsString()
                    + "' but the payload method is '" + payload.method().trim() + "'")
                    .withHint("make 'method' and the name in 'signature' agree");
            }
        });
    }

    /**
     * True when the payload's METHOD name equals its class name: that payload declares a
     * CONSTRUCTOR. Splicing it as a method would produce {@code public Foo Foo(...)} - one that
     * can never assign final fields - and for records a method-shaped "compact constructor"
     * that never runs.
     */
    public static boolean declaresConstructor(String methodName, TypeDeclaration<?> owner) {
        if (methodName == null || owner == null) {
            return false;
        }
        if (owner instanceof ClassOrInterfaceDeclaration cls) {
            return !cls.isInterface() && methodName.equals(cls.getNameAsString());
        }
        return methodName.equals(owner.getNameAsString());
    }

    // --- constructors ---

    private static BodyDeclaration<?> constructor(PayloadParser parser, TypeDeclaration<?> owner,
            CoderChangesPayload payload) {
        if (owner instanceof RecordDeclaration record && !assignsComponent(parser, payload.body())) {
            // No `this.x =`: the COMPACT form (the compiler assigns the components itself).
            List<BodyDeclaration<?>> parsed = parser.member(
                record.getNameAsString() + " { " + payload.body().trim() + " }", "record", record.getNameAsString());
            return (CompactConstructorDeclaration) parsed.get(0);
        }
        List<Parameter> expected = parser.signatureParameters(payload.signature())
            .orElseThrow(() -> new PayloadException("Cannot create constructor '%s': payload signature is missing"
                + " or malformed").withHint("send the constructor's parameters in 'signature'"));
        ConstructorDeclaration base = null;
        for (BodyDeclaration<?> member : owner.getMembers()) {
            if (member instanceof ConstructorDeclaration existing
                    && Identity.sameParameters(existing.getParameters(), expected)) {
                base = existing.clone();
                break;
            }
        }
        if (base == null) {
            ConstructorDeclaration created = new ConstructorDeclaration(owner.getNameAsString());
            created.addModifier(Modifier.Keyword.PUBLIC);
            created.setParameters(NodeMerger.cloneAll(expected));
            // The signature's type parameters and throws belong to the constructor being BUILT;
            // setting them on the parsed signature node (a throwaway) silently dropped them (N1).
            parser.signatureCallable(payload.signature()).ifPresent(callable -> {
                created.setTypeParameters(NodeMerger.cloneAll(callable.getTypeParameters()));
                created.setThrownExceptions(NodeMerger.cloneAll(callable.getThrownExceptions()));
            });
            base = created;
        }
        base.setBody(parser.constructorBody(payload.body()));
        return base;
    }

    /** A body assigns a component when it holds `this.x = ...` as real AST. */
    private static boolean assignsComponent(PayloadParser parser, String body) {
        return parser.constructorBody(body == null ? "" : body).findAll(AssignExpr.class).stream()
            .anyMatch(assign -> assign.getOperator() == AssignExpr.Operator.ASSIGN
                && assign.getTarget() instanceof FieldAccessExpr field
                && field.getScope() instanceof ThisExpr);
    }

    // --- methods ---

    private static MethodDeclaration method(WeaveContext ctx, TypeDeclaration<?> owner,
            CoderChangesPayload payload) {
        PayloadParser parser = ctx.parser();
        Optional<CallableDeclaration<?>> declared = parser.signatureCallable(payload.signature());
        // A COMPLETE declaration (`public static <T> T map(T in)`) states everything itself.
        if (declared.isPresent() && declared.get() instanceof MethodDeclaration full) {
            MethodDeclaration complete = full.clone();
            return complete;
        }
        MethodDeclaration base = existingMethod(ctx, owner, payload)
            .map(MethodDeclaration::clone)
            .orElseGet(() -> abstractMethod(ctx, payload));
        declared.ifPresent(callable -> overlay(base, callable));
        return base;
    }

    private static Optional<MethodDeclaration> existingMethod(WeaveContext ctx, TypeDeclaration<?> owner,
            CoderChangesPayload payload) {
        List<MethodDeclaration> candidates = owner.getMethodsByName(payload.method());
        Optional<List<Parameter>> expectedParams = ctx.parser().signatureParameters(payload.signature());
        if (expectedParams.isEmpty()) {
            if (candidates.size() > 1) {
                throw new PayloadException("Ambiguous overload for '%s': signature required"
                    .formatted(payload.method())).withHint("send the full signature of the overload to change");
            }
            if (candidates.size() == 1) {
                ctx.warn("no signature given: spliced into the only '%s' overload, %s"
                    .formatted(payload.method(), describe(candidates.get(0))));
                return Optional.of(candidates.get(0));
            }
            return Optional.empty();
        }
        List<MethodDeclaration> matching = candidates.stream()
            .filter(method -> Identity.sameParameters(method.getParameters(), expectedParams.get()))
            .toList();
        if (matching.size() > 1) {
            throw new PayloadException("Ambiguous overload for '%s': %d declared overloads match signature '%s'"
                .formatted(payload.method(), matching.size(), payload.signature()));
        }
        if (matching.size() == 1) {
            return Optional.of(matching.get(0));
        }
        NodeList<TypeParameter> expectedTypeParameters = ctx.parser().signatureCallable(payload.signature())
            .map(CallableDeclaration::getTypeParameters).orElseGet(NodeList::new);
        for (MethodDeclaration candidate : candidates) {
            if (Identity.sameErasure(candidate.getParameters(), Identity.variablesOf(candidate.getTypeParameters()),
                    expectedParams.get(), Identity.variablesOf(expectedTypeParameters))) {
                throw new PayloadException(("Erasure clash for '%s': signature '%s' has the same erasure as"
                    + " existing %s; javac would reject both. Re-emit the method as a full declaration to"
                    + " replace it").formatted(payload.method(), payload.signature(), describe(candidate)));
            }
        }
        return Optional.empty();
    }

    /** The bare signature carried onto the base: EVERY modifier keyword, type parameters, throws and return type. */
    private static void overlay(MethodDeclaration base, CallableDeclaration<?> declared) {
        for (Modifier modifier : declared.getModifiers()) {
            Modifier.Keyword keyword = modifier.getKeyword();
            if (VISIBILITY.contains(keyword)) {
                VISIBILITY.forEach(base::removeModifier);
            }
            if (!base.hasModifier(keyword)) {
                base.addModifier(keyword);
            }
        }
        if (!declared.getTypeParameters().isEmpty()) {
            base.setTypeParameters(NodeMerger.cloneAll(declared.getTypeParameters()));
        }
        if (!declared.getThrownExceptions().isEmpty()) {
            base.setThrownExceptions(NodeMerger.cloneAll(declared.getThrownExceptions()));
        }
        if (declared instanceof MethodDeclaration method) {
            base.setType(method.getType().clone());
        }
    }

    private static MethodDeclaration abstractMethod(WeaveContext ctx, CoderChangesPayload payload) {
        if (payload.signature() == null || !payload.signature().contains("(")) {
            throw new PayloadException("Cannot create method '%s': payload signature is missing or malformed"
                .formatted(payload.method())).withHint("send 'signature' as e.g. 'int size()'");
        }
        return parseAbstract(ctx, payload);
    }

    private static MethodDeclaration parseAbstract(WeaveContext ctx, CoderChangesPayload payload) {
        try {
            return ctx.parser().methodDeclaration(abstractDeclaration(ctx, payload));
        } catch (RuntimeException ex) {
            throw new PayloadException("Payload signature does not parse as a method declaration: "
                + ParseErrors.summary(ex.getMessage()), ex);
        }
    }

    // --- interfaces ---

    /** The interface's abstract signature: the matching method, or the one the signature declares. */
    private static Optional<MethodDeclaration> interfaceMethod(WeaveContext ctx, TypeDeclaration<?> owner,
            CoderChangesPayload payload) {
        if (!(owner instanceof ClassOrInterfaceDeclaration declared) || !declared.isInterface()) {
            return Optional.empty();
        }
        List<MethodDeclaration> sameName = owner.getMethodsByName(payload.method());
        Optional<List<Parameter>> expected = ctx.parser().signatureParameters(payload.signature());
        if (expected.isPresent()) {
            for (MethodDeclaration existing : sameName) {
                if (Identity.sameParameters(existing.getParameters(), expected.get())) {
                    return Optional.of(existing.clone());
                }
            }
        } else if (sameName.size() == 1) {
            return Optional.of(sameName.get(0).clone());
        }
        if (payload.signature() == null || !payload.signature().contains("(")) {
            return Optional.empty();
        }
        return Optional.of(parseAbstract(ctx, payload));
    }

    // --- the canonical abstract spelling ---

    private static String abstractDeclaration(WeaveContext ctx, CoderChangesPayload payload) {
        Optional<CallableDeclaration<?>> callable = ctx.parser().signatureCallable(payload.signature());
        if (callable.isEmpty()) {
            return "public %s %s(%s);".formatted(safeReturnType(payload.returns()),
                payload.method().trim(), PayloadParser.rawParameters(payload.signature()));
        }
        CallableDeclaration<?> declared = callable.get();
        String returnType = payload.returns() != null && !payload.returns().isBlank()
            ? payload.returns().trim()
            : declared instanceof MethodDeclaration method ? method.getType().asString() : "void";
        StringBuilder text = new StringBuilder("public ");
        if (!declared.getTypeParameters().isEmpty()) {
            text.append('<').append(join(declared.getTypeParameters())).append("> ");
        }
        text.append(returnType).append(' ').append(payload.method().trim()).append('(')
            .append(join(declared.getParameters())).append(')');
        if (!declared.getThrownExceptions().isEmpty()) {
            text.append(" throws ").append(join(declared.getThrownExceptions()));
        }
        return text.append(';').toString();
    }

    private static String join(List<? extends Node> nodes) {
        return String.join(", ", nodes.stream().map(Object::toString).toList());
    }

    private static String safeReturnType(String returns) {
        return returns == null || returns.isBlank() ? "void" : returns.trim();
    }

    private static String describe(MethodDeclaration method) {
        return method.getNameAsString() + "(" + join(method.getParameters()) + ")";
    }
}
