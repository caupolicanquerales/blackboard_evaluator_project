package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.Modifier;
import com.github.javaparser.ast.body.AnnotationDeclaration;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.ClassOrInterfaceDeclaration;
import com.github.javaparser.ast.body.EnumConstantDeclaration;
import com.github.javaparser.ast.body.EnumDeclaration;
import com.github.javaparser.ast.body.FieldDeclaration;
import com.github.javaparser.ast.body.Parameter;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;

import java.util.IdentityHashMap;
import java.util.Map;
import java.util.List;
import java.util.Optional;

/**
 * Merges parsed payload members into the owner by AST identity: same key means
 * replace-the-twin (when the text differs) or skip (when it does not); no key means
 * append. Never appends a second member the owner already declares, so re-weaving is
 * idempotent by construction. Record component routing lives here too: on a fresh record
 * shell or an existing record a `Type name` entry becomes a header component (once per
 * name); it is never a body member.
 */
public final class MemberWeaver {

    private MemberWeaver() {
    }

    /**
     * Every fragment ends in exactly one outcome, appended to {@code outcomes} as
     * {@code added|replaced|unchanged <identity key>}: nothing a payload carries can vanish
     * without a trace. {@code mode} says what an existing twin means: {@code ADD} leaves it alone,
     * {@code PATCH} merges what the fragment states, {@code REPLACE} swaps it wholesale. A missing
     * twin is always added (with the creation-time default visibility). {@code warn} receives a
     * non-fatal fact when a PATCH drops an explicit intent it cannot apply (N11).
     */
    public static boolean merge(TypeDeclaration<?> owner, List<BodyDeclaration<?>> fragments,
            PayloadParser parser, List<String> outcomes, Operation.Type mode, java.util.function.Consumer<String> warn) {
        boolean changed = false;
        Map<BodyDeclaration<?>, String> keys = new IdentityHashMap<>();
        for (BodyDeclaration<?> node : fragments) {
            if (owner instanceof RecordDeclaration record && node instanceof FieldDeclaration field
                    && isComponentShape(field)) {
                String name = field.getVariables().get(0).getNameAsString();
                Optional<Parameter> component = record.getParameters().stream()
                    .filter(p -> p.getNameAsString().equals(name)).findFirst();
                if (isStatic(field)) {
                    changed |= mergeNode(owner, node, parser, outcomes, keys, mode, warn);
                } else if (component.isPresent() && mode == Operation.Type.REPLACE) {
                    // REPLACE swaps the component's declared type; ADD/PATCH leave it alone (N5)
                    if (!Identity.same(component.get().getType(), field.getCommonType())) {
                        component.get().setType(field.getCommonType().clone());
                        outcomes.add("replaced component " + name);
                        changed = true;
                    } else {
                        outcomes.add("unchanged component " + name);
                    }
                } else if (component.isPresent()) {
                    outcomes.add("unchanged component " + name);
                } else {
                    record.addParameter(componentOf(field, parser));
                    outcomes.add("added component " + name);
                    changed = true;
                }
                continue;
            }
            changed |= mergeNode(owner, node, parser, outcomes, keys, mode, warn);
        }
        return changed;
    }

    private static boolean mergeNode(TypeDeclaration<?> owner, BodyDeclaration<?> node, PayloadParser parser,
            List<String> outcomes, Map<BodyDeclaration<?>, String> keys,
            Operation.Type mode, java.util.function.Consumer<String> warn) {
        String key = keys.computeIfAbsent(node, Identity::keyOf);
        return mergePrepared(owner, node, parser, outcomes, keys, mode, key, warn);
    }

    private static boolean mergePrepared(TypeDeclaration<?> owner, BodyDeclaration<?> node, PayloadParser parser,
            List<String> outcomes, Map<BodyDeclaration<?>, String> keys,
            Operation.Type mode, String key, java.util.function.Consumer<String> warn) {
        Optional<BodyDeclaration<?>> twin = findTwin(owner, node, key, keys);
        if (twin.isEmpty()) {
            if (!(owner instanceof ClassOrInterfaceDeclaration declared && declared.isInterface())
                    && !(owner instanceof AnnotationDeclaration)) {
                parser.applyDefaultVisibility(List.of(node));   // creation only; interface members stay implicit
                parser.widenConstantBodyOverrides(owner, node);   // D2: a public override target needs public overrides
            }
            addMember(owner, node);
            outcomes.add("added " + key);
            return true;
        }
        BodyDeclaration<?> existing = twin.get();
        if (Identity.sameStructure(existing, node)) {
            outcomes.add("unchanged " + key);
            return false;
        }
        if (mode == Operation.Type.ADD) {
            outcomes.add("unchanged " + key);
            return false;
        }
        warnDroppedParameterNames(existing, node, mode, key, warn);
        NodeMerger.Policy policy = mode == Operation.Type.REPLACE ? NodeMerger.Policy.REPLACE
            : NodeMerger.defaultPolicy(node);
        boolean changed = NodeMerger.merge(existing, node, policy, parser, outcomes, warn);
        if (changed) {
            keys.clear();   // a patched or replaced member may carry a new identity
        }
        outcomes.add((changed ? "replaced " : "unchanged ") + key);
        return changed;
    }

    /**
     * N11: a bodiless PATCH reconciles the declaration around the existing body but never takes the
     * payload's parameters (their names belong to a body that uses them). When the payload spells
     * different parameter names, that intent is dropped — say so instead of a silent "unchanged".
     */
    private static void warnDroppedParameterNames(BodyDeclaration<?> existing, BodyDeclaration<?> node,
            Operation.Type mode, String key, java.util.function.Consumer<String> warn) {
        if (mode != Operation.Type.PATCH
                || !(existing instanceof com.github.javaparser.ast.body.MethodDeclaration current)
                || !(node instanceof com.github.javaparser.ast.body.MethodDeclaration incoming)
                || incoming.getBody().isPresent()
                || incoming.hasModifier(Modifier.Keyword.ABSTRACT)
                || current.getParameters().size() != incoming.getParameters().size()) {
            return;
        }
        boolean namesDiffer = false;
        for (int i = 0; i < current.getParameters().size(); i++) {
            if (!current.getParameters().get(i).getNameAsString()
                    .equals(incoming.getParameters().get(i).getNameAsString())) {
                namesDiffer = true;
                break;
            }
        }
        if (namesDiffer) {
            warn.accept("PATCH of '" + key + "' spells parameter names but carries no body: parameter names are"
                + " only applied with a body, so the existing names survive");
        }
    }

    private static void addMember(TypeDeclaration<?> owner, BodyDeclaration<?> node) {
        if (node instanceof EnumConstantDeclaration constant && owner instanceof EnumDeclaration enumType) {
            // Enum constants must precede every other member; the entries list is the
            // only position javac accepts them at.
            enumType.getEntries().add(constant);
            return;
        }
        owner.addMember(node);
    }

    private static Optional<BodyDeclaration<?>> findTwin(TypeDeclaration<?> owner, BodyDeclaration<?> node,
            String nodeKey, Map<BodyDeclaration<?>, String> keys) {
        return TypeDeclarations.all(owner).stream()
            .filter(existing -> Identity.sameMember(existing, keys.computeIfAbsent(existing, Identity::keyOf),
                node, nodeKey))
            .findFirst();
    }

    /** A record component is a single declaration without an initializer. */
    private static boolean isComponentShape(FieldDeclaration field) {
        return field.getVariables().size() == 1
            && field.getVariables().get(0).getInitializer().isEmpty();
    }

    private static boolean isStatic(FieldDeclaration field) {
        return field.hasModifier(Modifier.Keyword.STATIC);
    }

    private static Parameter componentOf(FieldDeclaration field, PayloadParser parser) {
        String prefix = field.getAnnotations().isEmpty() ? ""
            : field.getAnnotations().stream().map(Object::toString)
                .reduce((a, b) -> a + " " + b).orElse("") + " ";
        String declaration = prefix + field.getCommonType().asString() + " "
            + field.getVariables().get(0).getNameAsString();
        return parser.parameter(declaration);
    }
}
