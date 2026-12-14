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
import com.github.javaparser.ast.expr.FieldAccessExpr;
import com.github.javaparser.ast.expr.ThisExpr;
import com.github.javaparser.ast.type.ArrayType;
import com.github.javaparser.ast.type.ClassOrInterfaceType;
import com.github.javaparser.ast.type.Type;
import com.github.javaparser.ast.type.TypeParameter;

import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * Resolves the payload's target method inside the owner, creates it when absent and
 * splices the body. {@link #splice} is the single entry point: it decides between the
 * interface signature, a constructor, a full-declaration replacement and the bare
 * contract spelling. Every reading of a signature goes through the Java grammar
 * ({@link PayloadParser#signatureCallable}); overloads are disambiguated on the AST
 * parameter model, and an unresolvable choice is reported, never guessed.
 */
public final class MethodWeaver {

    private static final List<Modifier.Keyword> CARRIED_MODIFIERS =
        List.of(Modifier.Keyword.STATIC, Modifier.Keyword.FINAL, Modifier.Keyword.SYNCHRONIZED);

    private MethodWeaver() {
    }

    /** Applies the payload's method stage to the owner: signature for interfaces, body otherwise. */
    public static void splice(WeaveContext ctx, TypeDeclaration<?> owner, CoderChangesPayload payload,
            String kind) {
        PayloadParser parser = ctx.parser();
        if ("interface".equals(kind)) {
            addAbstractIfAbsent(ctx, owner, payload)
                .ifPresent(method -> AnnotationWeaver.applyAll(method, payload.methodAnnotations(), parser));
            return;
        }
        if ("annotation".equals(kind) || payload.body().isBlank()) {
            return;
        }
        // A payload whose method name IS the class name declares a constructor: it must
        // splice into a ConstructorDeclaration - a MethodDeclaration named like the class
        // can never assign final fields (T2-017 storm).
        BodyDeclaration<?> target;
        if (declaresConstructor(payload.method(), owner)) {
            target = selectOrCreateConstructor(ctx, owner, payload);
        } else {
            // Full-declaration signatures replace the method wholesale; the bare contract
            // spelling keeps the create/select + reconcile path.
            Optional<MethodDeclaration> full = fullDeclaration(ctx, payload);
            if (full.isPresent()) {
                target = replaceInPlace(ctx, owner, full.get());
            } else {
                MethodDeclaration selected = selectOrCreate(ctx, owner, payload);
                reconcileFromSignature(ctx, selected, payload);
                target = selected;
            }
        }
        AnnotationWeaver.applyAll(target, payload.methodAnnotations(), parser);
        if (target instanceof MethodDeclaration asMethod) {
            asMethod.setBody(parser.body(payload.body()));
        } else if (target instanceof ConstructorDeclaration asCtor) {
            asCtor.setBody(parser.constructorBody(payload.body()));
        }
    }

    /** The method the payload's body belongs to: matched, or created from the signature. */
    public static MethodDeclaration selectOrCreate(WeaveContext ctx, TypeDeclaration<?> owner,
            CoderChangesPayload payload) {
        List<MethodDeclaration> candidates = owner.getMethodsByName(payload.method());
        Optional<List<Parameter>> expectedParams = ctx.parser().signatureParameters(payload.signature());
        if (expectedParams.isEmpty()) {
            if (candidates.size() > 1) {
                throw new IllegalStateException("Ambiguous overload for '%s': signature required"
                    .formatted(payload.method()));
            }
            if (candidates.size() == 1) {
                ctx.warn("no signature given: spliced into the only '%s' overload, %s"
                    .formatted(payload.method(), describe(candidates.get(0))));
                return candidates.get(0);
            }
            return createMethod(ctx, owner, payload);
        }
        List<MethodDeclaration> matching = candidates.stream()
            .filter(method -> MemberIdentity.sameParameters(method.getParameters(), expectedParams.get()))
            .toList();
        if (matching.size() > 1) {
            throw new IllegalStateException("Ambiguous overload for '%s': %d declared overloads match signature '%s'"
                .formatted(payload.method(), matching.size(), payload.signature()));
        }
        if (matching.size() == 1) {
            return matching.get(0);
        }
        NodeList<TypeParameter> expectedTypeParameters = ctx.parser().signatureCallable(payload.signature())
            .map(CallableDeclaration::getTypeParameters).orElseGet(NodeList::new);
        for (MethodDeclaration candidate : candidates) {
            if (sameErasure(candidate.getParameters(), variablesOf(candidate.getTypeParameters()),
                    expectedParams.get(), variablesOf(expectedTypeParameters))) {
                throw new IllegalStateException(("Erasure clash for '%s': signature '%s' has the same erasure as"
                    + " existing %s; javac would reject both. Re-emit the method as a full declaration to"
                    + " replace it").formatted(payload.method(), payload.signature(), describe(candidate)));
            }
        }
        return createMethod(ctx, owner, payload);
    }

    /**
     * True when the payload's METHOD name equals its class name: that payload declares a
     * CONSTRUCTOR. Splicing it as a MethodDeclaration would produce `public Foo Foo(...)`
     * - a method that can never assign final fields - so a CORRECT constructor payload
     * would be un-weavable forever and every attempt would charge the coder for the
     * weaver's own shape (observed live: the ReorderWindow storm, 2026-11-12).
     * The same trap exists for RECORDS, where a method-shaped compact constructor
     * (`public void Foo(...)`) is legal Java that NEVER RUNS - silently dead invariants
     * (observed live 2026-11-16: six records shipped guardless because the weaver
     * synthesized `public void <Type>(...)` for every compact-constructor payload).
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

    /** Select the constructor with matching parameters, or create it (public, bare body).
     *  Returns a BodyDeclaration because a record's compact constructor is modeled by
     *  JavaParser as its own node type, not a CallableDeclaration. */
    public static BodyDeclaration<?> selectOrCreateConstructor(WeaveContext ctx, TypeDeclaration<?> owner,
            CoderChangesPayload payload) {
        PayloadParser parser = ctx.parser();
        if (owner instanceof RecordDeclaration record && !assignsComponent(parser, payload.body())) {
            // A record guard that never assigns `this.x =` is the COMPACT form (the
            // compiler assigns the components itself). A body that DOES assign them is
            // an explicit CANONICAL constructor - legal in records only when it assigns
            // every component, which is exactly what such payloads do - so it must take
            // the generic path below, not the compact wrap (2026-11-16: wrapping a
            // canonical body into a compact form produced 'cannot assign a value to
            // final variable' and burned three attempts on the tool's own mistake).
            List<BodyDeclaration<?>> parsed = parser.member(
                record.getNameAsString() + " { " + payload.body().trim() + " }", "record",
                record.getNameAsString());
            CompactConstructorDeclaration fresh = (CompactConstructorDeclaration) parsed.get(0);
            Optional<CompactConstructorDeclaration> existing = record.getMembers().stream()
                .filter(CompactConstructorDeclaration.class::isInstance)
                .map(CompactConstructorDeclaration.class::cast)
                .findFirst();
            if (existing.isEmpty()) {
                record.addMember(fresh);
                return fresh;
            }
            // Re-declared in place: an identical body is left untouched (idempotent, lexical
            // preservation intact); a different one replaces the body of the same node.
            if (!existing.get().getBody().equals(fresh.getBody())) {
                existing.get().setBody(fresh.getBody().clone());
            }
            return existing.get();
        }
        List<Parameter> expectedParams = parser.signatureParameters(payload.signature())
            .orElseThrow(() -> new IllegalStateException(
                "Cannot create constructor '%s': payload signature is missing or malformed"
                    .formatted(payload.method())));
        for (BodyDeclaration<?> member : owner.getMembers()) {
            if (member instanceof ConstructorDeclaration ctor
                    && MemberIdentity.sameParameters(ctor.getParameters(), expectedParams)) {
                return ctor;
            }
        }
        ConstructorDeclaration created = new ConstructorDeclaration(owner.getNameAsString());
        created.addModifier(Modifier.Keyword.PUBLIC);
        created.setParameters(cloneAll(expectedParams));
        parser.signatureCallable(payload.signature()).ifPresent(callable -> {
            created.setTypeParameters(cloneAll(callable.getTypeParameters()));
            created.setThrownExceptions(cloneAll(callable.getThrownExceptions()));
        });
        owner.addMember(created);
        return created;
    }

    /** A body assigns a component when it holds `this.x = ...` as real AST: comments,
     *  string literals and `==` comparisons can never match. */
    private static boolean assignsComponent(PayloadParser parser, String body) {
        return parser.constructorBody(body == null ? "" : body).findAll(AssignExpr.class).stream()
            .anyMatch(assign -> assign.getOperator() == AssignExpr.Operator.ASSIGN
                && assign.getTarget() instanceof FieldAccessExpr field
                && field.getScope() instanceof ThisExpr);
    }

    /**
     * For {@code interface} payloads: the declared signature as an abstract method, added
     * when the interface does not declare THAT overload yet (name and normalized parameter
     * types). Returns the matching or created method so annotations land on the right
     * overload; empty when nothing was done.
     */
    public static Optional<MethodDeclaration> addAbstractIfAbsent(WeaveContext ctx, TypeDeclaration<?> owner,
            CoderChangesPayload payload) {
        if (!(owner instanceof ClassOrInterfaceDeclaration declared) || !declared.isInterface()) {
            return Optional.empty();
        }
        List<MethodDeclaration> sameName = owner.getMethodsByName(payload.method());
        Optional<List<Parameter>> expected = ctx.parser().signatureParameters(payload.signature());
        if (expected.isPresent()) {
            for (MethodDeclaration existing : sameName) {
                if (MemberIdentity.sameParameters(existing.getParameters(), expected.get())) {
                    return Optional.of(existing);
                }
            }
        } else if (sameName.size() == 1) {
            return Optional.of(sameName.get(0));
        }
        if (payload.signature() == null || !payload.signature().contains("(")) {
            return Optional.empty();
        }
        try {
            MethodDeclaration created = ctx.parser().methodDeclaration(abstractDeclaration(ctx, payload));
            owner.addMember(created);
            return Optional.of(created);
        } catch (RuntimeException ex) {
            throw new IllegalArgumentException("Payload signature does not parse as a method declaration: "
                + ParseErrors.firstLineOf(ex.getMessage()), ex);
        }
    }

    private static MethodDeclaration createMethod(WeaveContext ctx, TypeDeclaration<?> owner,
            CoderChangesPayload payload) {
        if (payload.signature() == null || !payload.signature().contains("(")) {
            throw new IllegalStateException("Cannot create method '%s': payload signature is missing or malformed"
                .formatted(payload.method()));
        }
        MethodDeclaration created;
        try {
            created = ctx.parser().methodDeclaration(abstractDeclaration(ctx, payload));
        } catch (RuntimeException ex) {
            throw new IllegalArgumentException("Payload signature does not parse as a method declaration: "
                + ParseErrors.firstLineOf(ex.getMessage()), ex);
        }
        reconcileFromSignature(ctx, created, payload);
        owner.addMember(created);
        return created;
    }

    /**
     * Carries the payload signature's declaration onto the method, read by the grammar: the
     * frozen test may demand a STATIC factory (`Resp.from(record)` referenced from a static
     * context), and an instance method can never satisfy it - without this, no payload
     * re-emit could ever converge (the T2-031 loop). A bare signature (`from(Foo r)`) has
     * nothing to carry. Only differences are applied, so an already-matching method is
     * left untouched and lexical preservation stays intact.
     */
    public static void reconcileFromSignature(WeaveContext ctx, MethodDeclaration target,
            CoderChangesPayload payload) {
        Optional<CallableDeclaration<?>> parsed = ctx.parser().signatureCallable(payload.signature());
        if (parsed.isEmpty()) {
            return;
        }
        CallableDeclaration<?> declared = parsed.get();
        boolean modified = false;
        for (Modifier.Keyword keyword : CARRIED_MODIFIERS) {
            if (declared.hasModifier(keyword) && !target.hasModifier(keyword)) {
                target.addModifier(keyword);
                modified = true;
            }
        }
        if (declared instanceof MethodDeclaration method && !method.getType().equals(target.getType())) {
            target.setType(method.getType().clone());
            modified = true;
        }
        if (!declared.getTypeParameters().isEmpty() && !declared.getTypeParameters().equals(target.getTypeParameters())) {
            target.setTypeParameters(cloneAll(declared.getTypeParameters()));
            modified = true;
        }
        if (!declared.getThrownExceptions().isEmpty()
                && !declared.getThrownExceptions().equals(target.getThrownExceptions())) {
            target.setThrownExceptions(cloneAll(declared.getThrownExceptions()));
            modified = true;
        }
        if (modified) {
            ctx.markReshaped();
        }
    }

    /** The abstract spelling of the payload signature, assembled from its parsed parts. */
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

    /**
     * The signature written as a COMPLETE declaration (`public static &lt;T&gt; T map(T in)`)
     * rather than the bare contract spelling (`map(T in)`): the grammar reads it as a
     * method (a bare spelling reads as constructor-shaped). When the payload ships the
     * full form, the method is REPLACED wholesale - modifiers, method-level type
     * parameters, return type and throws all ride the text, so no language shape needs a
     * new schema field or a reconciliation rule.
     */
    public static Optional<MethodDeclaration> fullDeclaration(WeaveContext ctx, CoderChangesPayload payload) {
        String bare = payload.method() == null ? "" : payload.method().trim();
        Optional<MethodDeclaration> parsed = ctx.parser().signatureCallable(payload.signature())
            .filter(MethodDeclaration.class::isInstance)
            .map(MethodDeclaration.class::cast)
            .filter(method -> method.getNameAsString().equals(bare));
        // The table spells bindings without visibility ("String headerName()") and coders
        // copy them verbatim into `signature`: default them PUBLIC like every other path -
        // package-private is never a table's intent for an API member.
        parsed.ifPresent(method -> PayloadParser.defaultPublicVisibility(List.of(method)));
        return parsed;
    }

    /** Swap the twin method in place (same name, matching parameters OR same erasure),
     *  or add when none exists. Same erasure IS the same method: javac rejects any other
     *  reading ("name clash ... same erasure"), so a generic rewrite of a concrete twin
     *  replaces it instead of clashing beside it.
     *
     *  The twin node itself is KEPT and re-declared in place - and only the parts that
     *  differ are touched: the file prints through lexical preservation, so replacing nodes
     *  loses indentation and any annotation the payload never mentions, and every needless
     *  setter risks the file falling back to the pretty printer. */
    public static MethodDeclaration replaceInPlace(WeaveContext ctx, TypeDeclaration<?> owner,
            MethodDeclaration declaration) {
        MethodDeclaration twin = null;
        for (MethodDeclaration existing : owner.getMethodsByName(declaration.getNameAsString())) {
            if (MemberIdentity.sameParameters(existing.getParameters(), declaration.getParameters())) {
                twin = existing;
                break;
            }
            if (twin == null && sameErasure(existing.getParameters(), variablesOf(existing.getTypeParameters()),
                    declaration.getParameters(), variablesOf(declaration.getTypeParameters()))) {
                twin = existing;
            }
        }
        if (twin == null) {
            owner.addMember(declaration);
            return declaration;
        }
        if (redeclareInPlace(twin, declaration)) {
            ctx.markReshaped();
        }
        return twin;
    }

    /** Returns whether anything about the declaration had to change. */
    private static boolean redeclareInPlace(MethodDeclaration target, MethodDeclaration source) {
        boolean changed = false;
        if (!target.getModifiers().equals(source.getModifiers())) {
            target.setModifiers(cloneAll(source.getModifiers()));
            changed = true;
        }
        if (!target.getTypeParameters().equals(source.getTypeParameters())) {
            target.setTypeParameters(cloneAll(source.getTypeParameters()));
            changed = true;
        }
        if (!target.getType().equals(source.getType())) {
            target.setType(source.getType().clone());
            changed = true;
        }
        if (!target.getParameters().equals(source.getParameters())) {
            target.setParameters(cloneAll(source.getParameters()));
            changed = true;
        }
        if (!target.getThrownExceptions().equals(source.getThrownExceptions())) {
            target.setThrownExceptions(cloneAll(source.getThrownExceptions()));
            changed = true;
        }
        if (target.isDefault() != source.isDefault()) {
            target.setDefault(source.isDefault());
            changed = true;
        }
        for (var annotation : source.getAnnotations()) {
            boolean alreadyPresent = target.getAnnotations().stream().anyMatch(present ->
                present.getNameAsString().equals(annotation.getNameAsString()));
            if (!alreadyPresent) {
                target.addAnnotation(annotation.clone());
                changed = true;
            }
        }
        return changed;
    }

    private static <T extends Node> NodeList<T> cloneAll(List<T> nodes) {
        NodeList<T> copy = new NodeList<>();
        for (T node : nodes) {
            @SuppressWarnings("unchecked")
            T cloned = (T) node.clone();
            copy.add(cloned);
        }
        return copy;
    }

    private static Map<String, TypeParameter> variablesOf(List<TypeParameter> parameters) {
        Map<String, TypeParameter> variables = new HashMap<>();
        parameters.forEach(parameter -> variables.put(parameter.getNameAsString(), parameter));
        return variables;
    }

    /** Same arity, same varargs-ness and pairwise equal erasures. */
    private static boolean sameErasure(List<Parameter> left, Map<String, TypeParameter> leftVariables,
            List<Parameter> right, Map<String, TypeParameter> rightVariables) {
        if (left.size() != right.size()) {
            return false;
        }
        for (int index = 0; index < left.size(); index++) {
            if (left.get(index).isVarArgs() != right.get(index).isVarArgs()
                    || !TypeIdentity.same(erasure(left.get(index).getType(), leftVariables),
                        erasure(right.get(index).getType(), rightVariables))) {
                return false;
            }
        }
        return true;
    }

    /** Erasure as javac sees it: generics cut to the raw type, the method's OWN type
     *  variables replaced by the erasure of their first bound ({@code Object} when unbounded). */
    private static Type erasure(Type type, Map<String, TypeParameter> variables) {
        if (type instanceof ArrayType array) {
            return new ArrayType(erasure(array.getComponentType(), variables));
        }
        if (type instanceof ClassOrInterfaceType declared) {
            TypeParameter variable = declared.getScope().isEmpty() ? variables.get(declared.getNameAsString()) : null;
            if (variable != null) {
                return variable.getTypeBound().isEmpty()
                    ? new ClassOrInterfaceType(null, "Object")
                    : erasure(variable.getTypeBound().get(0), Map.of());
            }
            ClassOrInterfaceType raw = declared.clone();
            raw.setTypeArguments((NodeList<Type>) null);
            return raw;
        }
        return type;
    }

    private static String describe(MethodDeclaration method) {
        return method.getNameAsString() + "(" + join(method.getParameters()) + ")";
    }
}
