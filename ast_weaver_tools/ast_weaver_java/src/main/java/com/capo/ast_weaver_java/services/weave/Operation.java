package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.records.OperationSpec;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.function.Supplier;

/**
 * One typed step of the internal pipeline. Every input channel is normalized into a list of
 * these: {@code members[]}, {@code declarations[]} and the legacy method fields become
 * {@code PATCH} steps (add when absent, otherwise merge what the text states); the
 * {@code operations[]} channel can also spell {@code ADD}, {@code REPLACE}, {@code REMOVE}
 * and {@code RENAME}.
 *
 * @param type     what to do
 * @param text     the declaration (ADD/PATCH/REPLACE), or null when {@code lazyText} supplies it
 * @param target   the declaration REMOVE/RENAME act on
 * @param newName  RENAME's new simple name
 * @param lazyText a text that can only be built once earlier steps ran (the legacy method
 *                 payload inspects the owner's current overloads); empty means "nothing to do"
 */
public record Operation(Type type, String text, String target, String newName,
        Supplier<Optional<String>> lazyText) {

    public enum Type { ADD, PATCH, REPLACE, REMOVE, RENAME }

    public static Operation of(Type type, String text) {
        return new Operation(type, text, null, null, null);
    }

    public static Operation deferred(Type type, Supplier<Optional<String>> lazyText) {
        return new Operation(type, null, null, null, lazyText);
    }

    /** The declaration text, building it now when it was deferred. */
    public Optional<String> resolvedText() {
        return lazyText != null ? lazyText.get() : Optional.ofNullable(text).filter(t -> !t.isBlank());
    }

    /** The payload's explicit {@code operations[]}, validated; run before every other step. */
    public static List<Operation> explicit(CoderChangesPayload payload) {
        List<Operation> operations = new ArrayList<>();
        for (OperationSpec spec : payload.operations()) {
            operations.add(fromSpec(spec));
        }
        return operations;
    }

    /** Problems of one spec as text, empty when it is well formed (collected by {@code Preflight}). */
    static List<String> problemsOf(OperationSpec spec, int index) {
        List<String> problems = new ArrayList<>();
        String label = "operations[" + index + "]";
        Type type = typeOf(spec == null ? null : spec.op());
        if (spec == null || type == null) {
            problems.add(label + ".op must be one of ADD, PATCH, REPLACE, REMOVE, RENAME but was '"
                + (spec == null ? null : spec.op()) + "'");
            return problems;
        }
        boolean needsText = type == Type.ADD || type == Type.PATCH || type == Type.REPLACE;
        if (needsText && isBlank(spec.text())) {
            problems.add(label + " (" + type + ") needs 'text'");
        }
        if ((type == Type.REMOVE || type == Type.RENAME) && isBlank(spec.target())) {
            problems.add(label + " (" + type + ") needs 'target'");
        }
        if (type == Type.RENAME && !isIdentifier(spec.to())) {
            problems.add(label + " (RENAME) needs 'to' to be a Java identifier but was '" + spec.to() + "'");
        }
        return problems;
    }

    private static Operation fromSpec(OperationSpec spec) {
        Type type = typeOf(spec.op());
        return new Operation(type, spec.text(), spec.target(), spec.to(), null);
    }

    private static Type typeOf(String op) {
        if (op == null) {
            return null;
        }
        try {
            return Type.valueOf(op.trim().toUpperCase(Locale.ROOT));
        } catch (IllegalArgumentException unknown) {
            return null;
        }
    }

    static boolean isIdentifier(String name) {
        return name != null && !name.isEmpty() && Character.isJavaIdentifierStart(name.codePointAt(0))
            && name.codePoints().allMatch(Character::isJavaIdentifierPart);
    }

    private static boolean isBlank(String text) {
        return text == null || text.isBlank();
    }
}
