package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.Modifier;
import com.github.javaparser.ast.Node;
import com.github.javaparser.ast.NodeList;
import com.github.javaparser.ast.body.AnnotationMemberDeclaration;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.CompactConstructorDeclaration;
import com.github.javaparser.ast.body.ConstructorDeclaration;
import com.github.javaparser.ast.body.EnumConstantDeclaration;
import com.github.javaparser.ast.body.FieldDeclaration;
import com.github.javaparser.ast.body.MethodDeclaration;
import com.github.javaparser.ast.body.Parameter;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.body.VariableDeclarator;
import com.github.javaparser.ast.nodeTypes.NodeWithAnnotations;
import com.github.javaparser.ast.nodeTypes.NodeWithModifiers;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.function.Consumer;

/**
 * The single merge engine: how an incoming declaration lands on the twin that already
 * exists. One patcher per kind (callable, field, type, everything else), one explicit
 * policy deciding how much of the twin survives:
 * <ul>
 *   <li>{@link Policy#REPLACE} - the incoming node IS the new definition.</li>
 *   <li>{@link Policy#PATCH} - what the payload states wins, what it omits survives (a
 *       body, Javadoc, unrelated annotations).</li>
 *   <li>{@link Policy#KEEP_EXISTING_BODY} - like PATCH, but an existing body is never touched:
 *       only the declaration around it is reconciled.</li>
 * </ul>
 * A payload node is a PARTIAL declaration: every attribute it spells is explicit and wins, every
 * attribute it leaves out is absent and the twin's value survives (visibility, {@code static},
 * {@code final}, {@code throws}, type parameters, body, field initializer). Default visibility
 * is a creation-time rule and never reaches this class.
 */
public final class NodeMerger {

    public enum Policy { REPLACE, PATCH, KEEP_EXISTING_BODY }

    private NodeMerger() {
    }

    /** How much of a twin survives a restatement by default, as its kind states. */
    public static Policy defaultPolicy(BodyDeclaration<?> node) {
        return DeclarationKinds.of(node).defaultPolicy();
    }

    /** Merges {@code node} into {@code twin}; returns whether the twin changed. */
    public static boolean merge(BodyDeclaration<?> twin, BodyDeclaration<?> node, Policy policy,
            PayloadParser parser, List<String> outcomes, Consumer<String> warn) {
        if (Identity.sameStructure(twin, node)) {
            return false;
        }
        if (policy != Policy.REPLACE && twin.getClass() == node.getClass()) {
            return DeclarationKinds.of(twin).patch(twin, node,
                new DeclarationKind.Merge(policy, parser, outcomes, warn));
        }
        twin.replace(node);
        return true;
    }

    /** The parts any declaration may carry: modifiers, annotations and a comment. */
    static boolean patchCarriers(BodyDeclaration<?> current, BodyDeclaration<?> incoming) {
        boolean changed = current instanceof NodeWithModifiers<?> target
            && incoming instanceof NodeWithModifiers<?> source && carryModifiers(target, source);
        return changed | carryAnnotations(current, incoming) | carryComment(current, incoming);
    }

    static boolean patchCompactConstructor(CompactConstructorDeclaration current,
            CompactConstructorDeclaration incoming, Policy policy) {
        return setBodyUnlessKept(current, incoming.getBody(), policy)
            | carryAnnotations(current, incoming) | carryComment(current, incoming);
    }

    /** Merges the members, annotations and record components of {@code incoming} into {@code current}. */
    public static boolean mergeType(TypeDeclaration<?> current, TypeDeclaration<?> incoming, PayloadParser parser,
            List<String> outcomes, Consumer<String> warn) {
        boolean changed = false;
        if (current instanceof RecordDeclaration record && incoming instanceof RecordDeclaration declared) {
            for (Parameter component : new ArrayList<>(declared.getParameters())) {
                if (record.getParameters().stream()
                        .noneMatch(p -> p.getNameAsString().equals(component.getNameAsString()))) {
                    record.addParameter(component.clone());
                    outcomes.add("added component " + component.getNameAsString());
                    changed = true;
                }
            }
        }
        changed |= carryAnnotations(current, incoming);
        return changed | MemberWeaver.merge(current, TypeDeclarations.all(incoming), parser, outcomes,
            Operation.Type.PATCH, warn);
    }

    /**
     * REPLACE for a whole type (N4): the incoming definition IS the type's new content. The type
     * node keeps its identity and place in the file; its modifiers, annotations, supertype
     * clauses, record components and members become the incoming ones, and every old member is
     * accounted as removed/replaced/unchanged against the incoming definition. Changing the
     * declaration kind is refused: that is a different type, not a replacement.
     */
    public static boolean replaceContents(TypeDeclaration<?> current, TypeDeclaration<?> incoming,
            List<String> outcomes) {
        String currentKind = TypeDeclarations.kindOf(current);
        String incomingKind = TypeDeclarations.kindOf(incoming);
        if (!currentKind.equals(incomingKind)) {
            throw new PayloadException("REPLACE cannot change '" + current.getNameAsString() + "' from "
                + currentKind + " to " + incomingKind)
                .withHint("send a " + currentKind + " declaration, or REMOVE the type and ADD the new one");
        }
        if (Identity.sameStructure(current, incoming)) {
            outcomes.add("unchanged type " + current.getNameAsString());
            return false;
        }
        List<BodyDeclaration<?>> incomingMembers = TypeDeclarations.all(incoming);
        for (BodyDeclaration<?> old : TypeDeclarations.all(current)) {
            Optional<BodyDeclaration<?>> twin = incomingMembers.stream()
                .filter(member -> Identity.sameMember(member, old)).findFirst();
            if (twin.isEmpty()) {
                outcomes.add("removed " + Identity.keyOf(old));
            } else {
                outcomes.add((Identity.sameStructure(twin.get(), old) ? "unchanged " : "replaced ")
                    + Identity.keyOf(old));
            }
        }
        for (BodyDeclaration<?> member : incomingMembers) {
            if (TypeDeclarations.all(current).stream().noneMatch(old -> Identity.sameMember(old, member))) {
                outcomes.add("added " + Identity.keyOf(member));
            }
        }
        current.setModifiers(incoming.getModifiers());
        current.setAnnotations(incoming.getAnnotations());
        current.setMembers(incoming.getMembers());
        DeclarationKinds.ofType(current).replaceHeader(current, incoming);
        if (incoming.getComment().isPresent()) {
            current.setComment(incoming.getComment().get().clone());
        }
        return true;
    }

    // --- callable patcher ---

    static boolean patchMethod(MethodDeclaration current, MethodDeclaration incoming, Policy policy) {
        boolean implemented = current.getBody().isPresent();
        boolean keepsBody = incoming.getBody().isEmpty() && !incoming.hasModifier(Modifier.Keyword.ABSTRACT);
        boolean changed = patchSignature(current, incoming, keepsBody);
        if (incoming.getBody().isPresent()) {
            changed |= setBodyUnlessKept(current, incoming.getBody().get(), policy);
        } else if (incoming.hasModifier(Modifier.Keyword.ABSTRACT) && implemented && policy != Policy.KEEP_EXISTING_BODY) {
            current.removeBody();
            changed = true;
        }
        return changed | carryComment(current, incoming);
    }

    static boolean patchConstructor(ConstructorDeclaration current, ConstructorDeclaration incoming,
            Policy policy) {
        boolean changed = carryModifiers(current, incoming);
        changed |= setBodyUnlessKept(current, incoming.getBody(), policy);
        return changed | carryAnnotations(current, incoming) | carryComment(current, incoming);
    }

    private static boolean setBodyUnlessKept(ConstructorDeclaration current,
            com.github.javaparser.ast.stmt.BlockStmt body, Policy policy) {
        if (policy == Policy.KEEP_EXISTING_BODY || Identity.sameStructure(current.getBody(), body)) {
            return false;
        }
        current.setBody(reuse(body));
        return true;
    }

    private static boolean setBodyUnlessKept(CompactConstructorDeclaration current,
            com.github.javaparser.ast.stmt.BlockStmt body, Policy policy) {
        if (policy == Policy.KEEP_EXISTING_BODY || Identity.sameStructure(current.getBody(), body)) {
            return false;
        }
        current.setBody(reuse(body));
        return true;
    }

    private static boolean setBodyUnlessKept(MethodDeclaration current,
            com.github.javaparser.ast.stmt.BlockStmt body, Policy policy) {
        if (current.getBody().isPresent()) {
            if (policy == Policy.KEEP_EXISTING_BODY || Identity.sameStructure(current.getBody().get(), body)) {
                return false;
            }
        }
        current.setBody(reuse(body));
        return true;
    }

    /**
     * Reconciles a method's declaration with the payload's partial one: explicit modifiers are
     * carried (see {@link #carryModifiers}), the return type is always explicit, parameters are
     * taken only when the payload brings the body that uses their names, type parameters and
     * {@code throws} only when stated, annotations are additive. Returns whether anything differed.
     */
    static boolean patchSignature(MethodDeclaration target, MethodDeclaration source, boolean bodyAbsent) {
        boolean changed = carryModifiers(target, source);
        if (!source.getTypeParameters().isEmpty() && !target.getTypeParameters().equals(source.getTypeParameters())) {
            target.setTypeParameters(cloneAll(source.getTypeParameters()));
            changed = true;
        }
        if (!target.getType().equals(source.getType())) {
            target.setType(source.getType().clone());
            changed = true;
        }
        if (!bodyAbsent && !target.getParameters().equals(source.getParameters())) {
            target.setParameters(cloneAll(source.getParameters()));
            changed = true;
        }
        if (!source.getThrownExceptions().isEmpty()
                && !target.getThrownExceptions().equals(source.getThrownExceptions())) {
            target.setThrownExceptions(cloneAll(source.getThrownExceptions()));
            changed = true;
        }
        return changed | carryAnnotations(target, source);
    }

    private static final List<Modifier.Keyword> VISIBILITY =
        List.of(Modifier.Keyword.PUBLIC, Modifier.Keyword.PROTECTED, Modifier.Keyword.PRIVATE);

    /**
     * Modifiers of a partial declaration: a visibility keyword the payload spells REPLACES the
     * twin's visibility; every other keyword it spells ({@code static}, {@code final},
     * {@code abstract}, ...) is added when missing. A keyword the payload omits is absent, not
     * "off": the twin keeps it.
     */
    static boolean carryModifiers(NodeWithModifiers<?> target, NodeWithModifiers<?> source) {
        boolean changed = false;
        for (Modifier modifier : source.getModifiers()) {
            Modifier.Keyword keyword = modifier.getKeyword();
            if (VISIBILITY.contains(keyword)) {
                boolean alreadyThat = target.hasModifier(keyword);
                if (!alreadyThat) {
                    VISIBILITY.forEach(target::removeModifier);
                    target.addModifier(keyword);
                    changed = true;
                }
            } else if (!target.hasModifier(keyword)) {
                target.addModifier(keyword);
                changed = true;
            }
        }
        return changed;
    }

    // --- field patcher ---

    /** A field restatement is partial: a variable's initializer survives unless the payload gives one. */
    static boolean patchField(FieldDeclaration current, FieldDeclaration incoming) {
        if (!sameNames(current, incoming)) {
            current.replace(incoming);
            return true;
        }
        boolean changed = carryModifiers(current, incoming);
        for (VariableDeclarator wanted : incoming.getVariables()) {
            VariableDeclarator existing = current.getVariables().stream()
                .filter(variable -> variable.getNameAsString().equals(wanted.getNameAsString()))
                .findFirst().orElse(null);
            if (existing == null) {
                current.addVariable(wanted.clone());
                changed = true;
                continue;
            }
            if (!existing.getType().equals(wanted.getType())) {
                existing.setType(wanted.getType().clone());
                changed = true;
            }
            if (wanted.getInitializer().isPresent() && (existing.getInitializer().isEmpty()
                    || !Identity.sameStructure(existing.getInitializer().get(), wanted.getInitializer().get()))) {
                existing.setInitializer(reuse(wanted.getInitializer().get()));
                changed = true;
            }
        }
        return changed | carryAnnotations(current, incoming) | carryComment(current, incoming);
    }

    private static boolean sameNames(FieldDeclaration left, FieldDeclaration right) {
        return left.getVariables().stream().map(VariableDeclarator::getNameAsString).anyMatch(
            name -> right.getVariables().stream().anyMatch(other -> other.getNameAsString().equals(name)));
    }

    // --- shared carriers ---

    /** Adds the payload's annotations the target lacks (by simple name); never removes one. */
    static boolean carryAnnotations(NodeWithAnnotations<?> target, NodeWithAnnotations<?> source) {
        return AnnotationWeaver.merge(target, source.getAnnotations());
    }

    static boolean patchEnumConstant(EnumConstantDeclaration current, EnumConstantDeclaration incoming) {
        boolean changed = false;
        if (!incoming.getArguments().isEmpty() && !current.getArguments().equals(incoming.getArguments())) {
            current.setArguments(cloneAll(incoming.getArguments()));
            changed = true;
        }
        if (!incoming.getClassBody().isEmpty() && !current.getClassBody().equals(incoming.getClassBody())) {
            current.setClassBody(cloneAll(incoming.getClassBody()));
            changed = true;
        }
        return changed | carryAnnotations(current, incoming) | carryComment(current, incoming);
    }

    static boolean patchAnnotationMember(AnnotationMemberDeclaration current,
            AnnotationMemberDeclaration incoming) {
        boolean changed = carryModifiers(current, incoming);
        if (!Identity.same(current.getType(), incoming.getType())) {
            current.setType(incoming.getType().clone());
            changed = true;
        }
        if (incoming.getDefaultValue().isPresent()
                && !incoming.getDefaultValue().equals(current.getDefaultValue())) {
            current.setDefaultValue(incoming.getDefaultValue().get().clone());
            changed = true;
        }
        return changed | carryAnnotations(current, incoming) | carryComment(current, incoming);
    }

    /** The existing Javadoc/comment wins; the payload's is taken only when none exists. */
    static boolean carryComment(Node target, Node source) {
        if (target.getComment().isEmpty() && source.getComment().isPresent()) {
            target.setComment(source.getComment().get().clone());
            return true;
        }
        return false;
    }

    /** A fragment that carries its payload text moves as is (the text stays verbatim); anything else is cloned. */
    @SuppressWarnings("unchecked")
    private static <T extends Node> T reuse(T node) {
        return PayloadText.carries(node) ? node : (T) node.clone();
    }

    static <T extends Node> NodeList<T> cloneAll(List<T> nodes) {
        NodeList<T> copy = new NodeList<>();
        for (T node : nodes) {
            @SuppressWarnings("unchecked")
            T cloned = (T) node.clone();
            copy.add(cloned);
        }
        return copy;
    }
}
