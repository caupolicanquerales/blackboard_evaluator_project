package com.capo.ast_weaver_java.records;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

/**
 * One explicit operation of the payload's {@code operations[]} channel.
 *
 * @param op     {@code ADD} (add when absent, leave an existing twin alone), {@code PATCH}
 *               (add when absent, otherwise merge what the text states), {@code REPLACE}
 *               (add when absent, otherwise swap the twin wholesale - on a whole type this
 *               replaces its members, clauses and record components, never its kind),
 *               {@code REMOVE} or {@code RENAME}
 * @param text   the declaration for ADD/PATCH/REPLACE
 * @param target the declaration REMOVE/RENAME act on, spelled as a member without its body
 *               ({@code "int n(String a)"}, {@code "int count"}, {@code "enum Color {}"}).
 *               Resolved in the owner first, then in its nested types (a unique match only;
 *               an ambiguous one is refused with the {@code export} to use). On a record, a
 *               single-variable field target ({@code "int x"}) names a header component.
 * @param to     the new simple name for RENAME
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record OperationSpec(String op, String text, String target, String to) {
}
