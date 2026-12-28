package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.expr.SimpleName;
import com.github.javaparser.ast.stmt.BlockStmt;

import java.util.List;
import java.util.Optional;
import java.util.function.Consumer;

/**
 * Everything the pipeline needs to know about ONE kind of declaration, registered once in
 * {@link DeclarationKinds}. Every method but {@link #key} has a safe generic default, so a new kind
 * only states what is special about it.
 */
interface DeclarationKind<T extends BodyDeclaration<?>> {

    /** What a merge needs besides the two declarations. */
    record Merge(NodeMerger.Policy policy, PayloadParser parser, List<String> outcomes, Consumer<String> warn) {
    }

    /** The coarse identity bucket of a member. */
    String key(T member);

    /** Whether two declarations of this kind with these keys are the same member. */
    default boolean same(T left, String leftKey, T right, String rightKey) {
        return leftKey.equals(rightKey);
    }

    /** How much of an existing twin survives a restatement. */
    default NodeMerger.Policy defaultPolicy() {
        return NodeMerger.Policy.PATCH;
    }

    /** Lands {@code incoming} on its twin of the same kind; returns whether the twin changed. */
    default boolean patch(T current, T incoming, Merge merge) {
        return NodeMerger.patchCarriers(current, incoming);
    }

    /** The identifier a RENAME rewrites, or {@code null} when the kind has none. */
    default SimpleName nameNode(T twin, BodyDeclaration<?> wanted) {
        return null;
    }

    default void rename(T twin, BodyDeclaration<?> wanted, String newName) {
        throw new PayloadException("RENAME is not supported for " + Identity.keyOf(twin));
    }

    default void remove(TypeDeclaration<?> container, T twin, BodyDeclaration<?> wanted) {
        twin.remove();
    }

    /** The executable body, for the kinds that have one. */
    default Optional<BlockStmt> body(T member) {
        return Optional.empty();
    }

    default void setBody(T member, BlockStmt body) {
        throw new IllegalStateException("a " + member.getClass().getSimpleName() + " has no body");
    }
}
