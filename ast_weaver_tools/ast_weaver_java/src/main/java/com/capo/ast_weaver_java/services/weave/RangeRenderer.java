package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.ImportDeclaration;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.EnumConstantDeclaration;
import com.github.javaparser.ast.body.EnumDeclaration;
import com.github.javaparser.ast.body.Parameter;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.stmt.BlockStmt;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Optional;
import java.util.Set;

/**
 * Renders an edited existing file by rewriting only the text ranges of what changed: a changed
 * member is re-emitted in place, a removed one deleted, an added one inserted after the last
 * member, a changed type header replaced, new imports inserted after the last import. Every
 * other byte of the file - formatting, comments, blank lines - is the original. Members that
 * came from payload text are emitted VERBATIM ({@link PayloadText}).
 *
 * <p>It declines (empty result) whenever it cannot be exact: enum constants changed, a type
 * disappeared, or the enum has no member section to add to. The caller then validates the text
 * and falls back to printing the whole file.
 */
final class RangeRenderer {

    private record Edit(int start, int end, String text) {
    }

    private final FileSnapshot snapshot;
    private final java.util.Map<com.github.javaparser.ast.Node, WeaveContext.NameEdit> nameEdits;
    private final List<Edit> edits = new ArrayList<>();

    private RangeRenderer(FileSnapshot snapshot,
            java.util.Map<com.github.javaparser.ast.Node, WeaveContext.NameEdit> nameEdits) {
        this.snapshot = snapshot;
        this.nameEdits = nameEdits;
    }

    static Optional<String> render(FileSnapshot snapshot, CompilationUnit cu,
            java.util.Map<com.github.javaparser.ast.Node, WeaveContext.NameEdit> nameEdits) {
        if (!snapshot.complete()) {
            return Optional.empty();
        }
        RangeRenderer renderer = new RangeRenderer(snapshot, nameEdits);
        for (TypeDeclaration<?> type : snapshot.topLevel) {
            if (cu.getTypes().stream().noneMatch(current -> current == type)) {
                return Optional.empty();
            }
            if (!renderer.diffType(type)) {
                return Optional.empty();
            }
        }
        renderer.addImports(cu);
        renderer.appendNewTypes(cu);
        return renderer.apply();
    }

    private Optional<String> apply() {
        edits.sort(Comparator.comparingInt(Edit::start).thenComparingInt(Edit::end).reversed());
        String text = snapshot.source;
        int limit = Integer.MAX_VALUE;
        for (Edit edit : edits) {
            if (edit.end() > limit) {
                return Optional.empty();   // overlapping edits: not exact
            }
            text = text.substring(0, edit.start()) + edit.text() + text.substring(edit.end());
            limit = edit.start();
        }
        return Optional.of(text);
    }

    // --- imports and new top-level types ---

    private void addImports(CompilationUnit cu) {
        List<String> added = new ArrayList<>();
        for (ImportDeclaration declaration : cu.getImports()) {
            if (!snapshot.importKeys.contains(FileSnapshot.importKey(declaration))) {
                added.add(declaration.toString().strip());
            }
        }
        if (added.isEmpty()) {
            return;
        }
        String lines = String.join("\n", added);
        if (snapshot.lastImportEnd >= 0) {
            edits.add(new Edit(snapshot.lastImportEnd, snapshot.lastImportEnd, "\n" + lines));
        } else if (snapshot.packageEnd >= 0) {
            edits.add(new Edit(snapshot.packageEnd, snapshot.packageEnd, "\n\n" + lines));
        } else {
            edits.add(new Edit(0, 0, lines + "\n\n"));
        }
    }

    private void appendNewTypes(CompilationUnit cu) {
        Set<TypeDeclaration<?>> known = java.util.Collections.newSetFromMap(new IdentityHashMap<>());
        known.addAll(snapshot.topLevel);
        StringBuilder appended = new StringBuilder();
        for (TypeDeclaration<?> type : cu.getTypes()) {
            if (!known.contains(type)) {
                appended.append("\n").append(type.toString().strip()).append("\n");
            }
        }
        if (appended.length() > 0) {
            String prefix = snapshot.source.endsWith("\n") ? "" : "\n";
            edits.add(new Edit(snapshot.source.length(), snapshot.source.length(), prefix + appended));
        }
    }

    // --- types ---

    private boolean diffType(TypeDeclaration<?> type) {
        FileSnapshot.TypeState state = snapshot.types.get(type);
        if (state == null) {
            return false;
        }
        if (!FileSnapshot.signatureOf(type).equals(state.signature()) && !spliceComponents(type, state)) {
            edits.add(new Edit(state.typeBegin(), state.bodyOpen(), headerText(type) + " "));
        }
        if (type instanceof EnumDeclaration enumType && !sameEntries(enumType, state)) {
            if (!diffEntries(enumType, state)) {
                return false;
            }
        }
        Set<BodyDeclaration<?>> originals = identitySet();
        state.members().forEach(member -> originals.add(member.node()));
        Set<BodyDeclaration<?>> current = identitySet();
        current.addAll(type.getMembers());
        List<BodyDeclaration<?>> added = new ArrayList<>();
        for (BodyDeclaration<?> member : type.getMembers()) {
            if (!originals.contains(member)) {
                added.add(member);
            }
        }
        String indent = indentOf(state);
        for (FileSnapshot.MemberState member : state.members()) {
            String memberIndent = indentAt(member.start(), indent);
            if (current.contains(member.node())) {
                if (member.node() instanceof TypeDeclaration<?> nested && snapshot.types.containsKey(nested)) {
                    if (!diffType(nested)) {
                        return false;
                    }
                } else {
                    WeaveContext.NameEdit nameEdit = nameEdits.get(member.node());
                    if (nameEdit != null) {
                        // RENAME: rewrite only the identifier's range, the member keeps its layout (N12)
                        edits.add(new Edit(nameEdit.start(), nameEdit.end(), nameEdit.text()));
                    } else if (!member.node().toString().equals(member.printed())) {
                        edits.add(bodyOnlyEdit(member, memberIndent)
                            .orElseGet(() -> new Edit(member.start(), member.end(),
                                emitKeepingTrailing(member, memberIndent))));
                    }
                }
                continue;
            }
            Optional<BodyDeclaration<?>> replacement = added.stream()
                .filter(candidate -> Identity.keyOf(candidate).equals(Identity.keyOf(member.node()))).findFirst();
            if (replacement.isPresent()) {
                added.remove(replacement.get());
                edits.add(new Edit(member.start(), member.end(), emitKeepingTrailing(member, replacement.get(),
                    memberIndent)));
            } else {
                edits.add(deletion(member));
            }
        }
        return added.isEmpty() || insert(type, state, added, indent);
    }

    /** Appends items after the last one of a comma-separated list, in the list's own style. */
    private void appendSeparated(int listBegin, int lastEnd, String itemIndent, List<String> items) {
        String separator = snapshot.source.substring(listBegin, lastEnd).contains("\n") ? ",\n" + itemIndent : ", ";
        edits.add(new Edit(lastEnd, lastEnd, separator + String.join(separator, items)));
    }

    /**
     * Components only APPENDED to a record header are spliced after the last original one, so the
     * header keeps its layout. Returns false when the header changed in any other way.
     */
    private boolean spliceComponents(TypeDeclaration<?> type, FileSnapshot.TypeState state) {
        if (!(type instanceof RecordDeclaration record) || record.getName().getRange().isEmpty()) {
            return false;
        }
        for (int original = record.getParameters().size() - 1; original > 0; original--) {
            RecordDeclaration before = record.clone();
            while (before.getParameters().size() > original) {
                before.getParameters().remove(original);
            }
            if (!FileSnapshot.signatureOf(before).equals(state.signature())) {
                continue;
            }
            Parameter last = record.getParameter(original - 1);
            if (last.getRange().isEmpty()) {
                return false;
            }
            int start = snapshot.lines.startOffset(last.getRange().get());
            int end = snapshot.lines.endOffset(last.getRange().get());
            if (end > state.bodyOpen()
                    || !snapshot.source.substring(start, end).endsWith(last.getNameAsString())) {
                return false;
            }
            appendSeparated(snapshot.lines.endOffset(record.getName().getRange().get()), end,
                indentAt(start, indentOf(state)), record.getParameters().stream().skip(original)
                    .map(component -> component.toString()).toList());
            return true;
        }
        return false;
    }

    private boolean insert(TypeDeclaration<?> type, FileSnapshot.TypeState state, List<BodyDeclaration<?>> added,
            String indent) {
        String lastIndent = state.members().isEmpty() ? indent : indentAt(
            state.members().get(state.members().size() - 1).start(), indent);
        List<String> texts = added.stream().map(node -> lastIndent + emit(node, lastIndent)).toList();
        if (state.members().isEmpty()) {
            if (type instanceof EnumDeclaration) {
                return insertAfterConstants(state, added);
            }
            edits.add(new Edit(state.bodyOpen() + 1, state.bodyOpen() + 1,
                "\n" + String.join("\n\n", texts) + "\n"));
            return true;
        }
        int lastEnd = state.members().stream().mapToInt(FileSnapshot.MemberState::end).max().orElseThrow();
        boolean closesOnSameLine = snapshot.source.substring(lastEnd, state.closeBrace()).indexOf('\n') < 0;
        edits.add(new Edit(lastEnd, lastEnd, "\n\n" + String.join("\n\n", texts)
            + (closesOnSameLine ? "\n" : "")));
        return true;
    }

    /**
     * Splices an enum's FIRST member(s) after its constant list, without a whole-file reprint:
     * - a ';' already closes the list (enum C { A { … }; } , enum C { A; }): members go right after it;
     * - no ';' (enum C { A, B }): the ';' and the members go after the last constant (before that
     *   constant's same-line comment, which then follows the ';');
     * - neither constants nor ';' (enum C { }): the JLS-required ';' plus members go after '{'.
     * O1/D8: every one of these used to fall back to pretty-printing the whole file.
     */
    private boolean insertAfterConstants(FileSnapshot.TypeState state, List<BodyDeclaration<?>> added) {
        int count = state.entries().size();
        String constantIndent = count > 0
            ? indentAt(state.entrySpans().get(count - 1)[0], indentOf(state))
            : indentOf(state);
        String body = String.join("\n\n", added.stream().map(node -> constantIndent + emit(node, constantIndent))
            .toList());
        int semicolon = state.enumSemicolon();
        if (semicolon >= 0) {
            boolean closesOnSameLine = snapshot.source.substring(semicolon + 1, state.closeBrace()).indexOf('\n') < 0;
            edits.add(new Edit(semicolon + 1, semicolon + 1, "\n\n" + body + (closesOnSameLine ? "\n" : "")));
            return true;
        }
        if (count == 0) {
            edits.add(new Edit(state.bodyOpen() + 1, state.bodyOpen() + 1, ";\n\n" + body));
            return true;
        }
        if (state.entries().get(count - 1).getRange().isEmpty()) {
            return false;
        }
        int rawEnd = snapshot.lines.endOffset(state.entries().get(count - 1).getRange().get());
        int tailEnd = tailEnd(rawEnd);
        if (tailEnd == rawEnd) {
            edits.add(new Edit(rawEnd, rawEnd, ";\n\n" + body));
        } else {
            edits.add(new Edit(rawEnd, rawEnd, ";"));
            edits.add(new Edit(tailEnd, tailEnd, "\n\n" + body));
        }
        return true;
    }

    /**
     * When only a callable's BODY changed (its declaration prints as before, Javadoc and
     * annotations included), just the body's range is rewritten and the rest of the member keeps
     * its original text.
     */
    private static Optional<Edit> bodyOnlyEdit(FileSnapshot.MemberState member, String indent) {
        if (member.body() == null) {
            return Optional.empty();
        }
        BodyDeclaration<?> node = member.node();
        BlockStmt body = blockOf(node).orElse(null);
        if (body == null) {
            return Optional.empty();
        }
        String bodyNow = body.toString();
        String printedNow = node.toString();
        String printedBefore = member.printed();
        if (!printedNow.endsWith(bodyNow) || !printedBefore.endsWith(member.body().printed())) {
            return Optional.empty();
        }
        String headerNow = printedNow.substring(0, printedNow.length() - bodyNow.length());
        String headerBefore = printedBefore.substring(0, printedBefore.length() - member.body().printed().length());
        if (!headerNow.equals(headerBefore)) {
            return Optional.empty();
        }
        return Optional.of(new Edit(member.body().start(), member.body().end(),
            reindent(PayloadText.unchanged(body).orElse(bodyNow), indent)));
    }

    private static boolean sameEntries(EnumDeclaration type, FileSnapshot.TypeState state) {
        if (type.getEntries().size() != state.entries().size()) {
            return false;
        }
        for (int i = 0; i < state.entries().size(); i++) {
            if (type.getEntries().get(i) != state.entries().get(i)
                    || !type.getEntries().get(i).toString().equals(state.entryPrinted().get(i))) {
                return false;
            }
        }
        return true;
    }

    /**
     * N12: an enum's constant changes are rendered by rewriting only the constant-list region —
     * from just after '{' through the ';' that closes the list (when present) — instead of forcing
     * a whole-file reprint. The original one-line / multi-line separator style and indentation are
     * kept; the rest of the file (members, other types) stays byte-identical.
     */
    private boolean diffEntries(EnumDeclaration type, FileSnapshot.TypeState state) {
        return appendsOnly(type, state) ? spliceEntries(type, state) : rewriteEntries(type, state);
    }

    /** D1: the list is unchanged except for constants appended after its last entry. */
    private boolean appendsOnly(EnumDeclaration type, FileSnapshot.TypeState state) {
        int original = state.entries().size();
        if (original == 0 || type.getEntries().size() <= original) {
            return false;
        }
        for (int i = 0; i < original; i++) {
            if (type.getEntries().get(i) != state.entries().get(i)
                    || !type.getEntries().get(i).toString().equals(state.entryPrinted().get(i))) {
                return false;
            }
        }
        return true;
    }

    /**
     * D1: appended constants are spliced in directly after the last entry's own text, so nothing else in
     * the list is touched. Before the ';' the new constants go in the list's own separator style. When the
     * list has no ';' and the last entry carries a comment, the comma goes right after the entry and the
     * new constants follow the comment, each on its own line.
     */
    private boolean spliceEntries(EnumDeclaration type, FileSnapshot.TypeState state) {
        int original = state.entries().size();
        EnumConstantDeclaration last = state.entries().get(original - 1);
        if (last.getRange().isEmpty()) {
            return false;
        }
        int rawEnd = snapshot.lines.endOffset(last.getRange().get());
        int tailEnd = tailEnd(rawEnd);
        int begin = state.bodyOpen() + 1;
        boolean multiline = snapshot.source.substring(begin, rawEnd).contains("\n");
        String indent = indentAt(state.entrySpans().get(original - 1)[0], indentOf(state));
        List<String> added = type.getEntries().subList(original, type.getEntries().size()).stream()
            .map(constant -> emit(constant, indent)).toList();        String comment = commentOf(rawEnd, tailEnd);
        if (comment.isEmpty()) {
            appendSeparated(begin, rawEnd, indent, added);
        } else {
            boolean semicolon = snapshot.source.substring(rawEnd, tailEnd).strip().startsWith(";");
            edits.add(new Edit(rawEnd, tailEnd, "," + " " + comment + "\n" + indent
                + String.join(",\n" + indent, added) + (semicolon ? ";" : "")));
        }
        return true;
    }

    /** The end of an entry's tail: its separator (',' or ';') and the same-line comment after it. */
    private int tailEnd(int rawEnd) {
        String source = snapshot.source;
        int cursor = rawEnd;
        while (cursor < source.length() && (source.charAt(cursor) == ' ' || source.charAt(cursor) == '\t')) {
            cursor++;
        }
        if (cursor < source.length() && (source.charAt(cursor) == ',' || source.charAt(cursor) == ';')) {
            cursor++;
        }
        return PayloadText.endOfTrailingLineComment(source, cursor);
    }

    /** The same-line comment of an entry's tail, without its separator ("" when there is none). */
    private String commentOf(int rawEnd, int tailEnd) {
        String tail = snapshot.source.substring(rawEnd, tailEnd).strip();
        return (tail.startsWith(",") || tail.startsWith(";") ? tail.substring(1) : tail).strip();
    }

    /**
     * Any other change to the constant list rewrites the region from after '{' to the ';' (or to the last
     * entry when there is none). Each kept constant keeps its own trailing comment on its line (D1).
     */
    private boolean rewriteEntries(EnumDeclaration type, FileSnapshot.TypeState state) {
        int begin = state.bodyOpen() + 1;
        List<int[]> spans = state.entrySpans();
        EnumConstantDeclaration lastEntry = spans.isEmpty() ? null : state.entries().get(spans.size() - 1);
        int lastEntryEnd = lastEntry == null || lastEntry.getRange().isEmpty() ? begin
            : tailEnd(snapshot.lines.endOffset(lastEntry.getRange().get()));
        boolean hadSemicolon = state.enumSemicolon() >= 0;
        int regionEnd = hadSemicolon ? state.enumSemicolon() + 1 : lastEntryEnd;
        if (regionEnd < begin || regionEnd > snapshot.source.length()) {
            return false;
        }
        boolean multiline = snapshot.source.substring(begin, regionEnd).contains("\n");
        String indent = spans.isEmpty() ? indentOf(state) : indentAt(spans.get(0)[0], indentOf(state));
        List<EnumConstantDeclaration> entries = type.getEntries();
        boolean needsSemicolon = hadSemicolon || !type.getMembers().isEmpty();
        List<String> comments = entries.stream().map(entry -> trailingOf(state, entry, regionEnd)).toList();
        boolean keepLines = multiline || comments.stream().anyMatch(comment -> !comment.isEmpty());
        String separator = keepLines ? "\n" + indent : " ";
        StringBuilder text = new StringBuilder(keepLines ? "\n" + indent : " ");
        for (int i = 0; i < entries.size(); i++) {
            boolean last = i == entries.size() - 1;
            String comment = comments.get(i);
            text.append(withoutTrailing(emit(entries.get(i), indent), comment))
                .append(!last ? "," : needsSemicolon ? ";" : "")
                .append(comment.isEmpty() ? "" : " " + comment);
            if (!last) {
                text.append(separator);
            }
        }
        if (entries.isEmpty() && needsSemicolon) {
            text.append(";");
        }
        edits.add(new Edit(begin, regionEnd, text.toString()));
        return true;
    }

    /**
     * The comment an ORIGINAL constant carries on its line, when that comment lies inside the rewritten
     * region (a comment after the closing ';' is outside it and stays where it is). Empty otherwise.
     */
    private String trailingOf(FileSnapshot.TypeState state, EnumConstantDeclaration entry, int regionEnd) {
        int index = -1;
        for (int i = 0; i < state.entries().size(); i++) {
            if (state.entries().get(i) == entry) {
                index = i;
            }
        }
        if (index < 0 || entry.getRange().isEmpty()) {
            return "";
        }
        int rawEnd = snapshot.lines.endOffset(entry.getRange().get());
        int tailEnd = tailEnd(rawEnd);
        return tailEnd <= regionEnd ? commentOf(rawEnd, tailEnd) : "";
    }

    /** Deletes the member together with the indentation and newline in front of it. */
    private Edit deletion(FileSnapshot.MemberState member) {
        int start = member.start();
        String source = snapshot.source;
        while (start > 0 && (source.charAt(start - 1) == ' ' || source.charAt(start - 1) == '\t')) {
            start--;
        }
        if (start > 0 && source.charAt(start - 1) == '\n') {
            start--;
            if (start > 0 && source.charAt(start - 1) == '\r') {
                start--;
            }
        }
        return new Edit(start, member.end(), "");
    }

    /** The text of a type's header (modifiers, annotations, name, clauses) without body or Javadoc. */
    private static String headerText(TypeDeclaration<?> type) {
        TypeDeclaration<?> shell = type.clone();
        shell.getMembers().clear();
        if (shell instanceof EnumDeclaration enumType) {
            enumType.getEntries().clear();
        }
        shell.removeComment();
        String text = shell.toString();
        return text.substring(0, text.lastIndexOf('{')).stripTrailing();
    }

    // --- member text ---

    /** A re-emitted member keeps the same-line comment it had (D5/D6), unless its own text already carries one. */
    private String emitKeepingTrailing(FileSnapshot.MemberState member, String indent) {
        return emitKeepingTrailing(member, member.node(), indent);
    }

    /**
     * Re-emits a changed member with the comments it had. The parser attaches a same-line comment to the
     * node, and the pretty printer prints it above the member (D5, D7): so the printed copy of the trailing
     * comment is removed and the original one put back after the member. When the member's annotations are
     * unchanged and a comment sat between them and the declaration, the original text up to the declaration
     * is kept and only the declaration is printed (D7).
     */
    private String emitKeepingTrailing(FileSnapshot.MemberState member, BodyDeclaration<?> node, String indent) {
        String trailing = member.trailing();
        String text;
        if (PayloadText.unchanged(node).isPresent()) {
            text = emit(node, indent);
        } else if (member.header() != null && member.annotations().equals(FileSnapshot.annotationsOf(node))) {
            text = member.header() + emit(declarationOnly(node), indent);
        } else if (trailing.isEmpty()) {
            text = emit(node, indent);
        } else {
            text = withoutTrailing(emit(node, indent), trailing);
        }
        return trailing.isEmpty() || text.contains(trailing) ? text : text + " " + trailing;
    }

    /** The printed text without the given comment, which is printed on a line of its own or at the end of one. */
    private static String withoutTrailing(String text, String comment) {
        if (comment.isEmpty()) {
            return text;
        }
        String quoted = java.util.regex.Pattern.quote(comment);
        String ownLine = text.replaceAll("(?m)^[ \\t]*" + quoted + "[ \\t]*\\R", "");
        String without = ownLine.contains(comment) ? ownLine.replace(comment, "").stripTrailing() : ownLine;
        return without.stripLeading();   // the printer indented the declaration it printed after the comment (D3)
    }

    /** The node without any comment and without its annotations: the declaration alone. */
    private static BodyDeclaration<?> declarationOnly(BodyDeclaration<?> node) {
        BodyDeclaration<?> shell = node.clone();
        shell.getAllContainedComments().forEach(com.github.javaparser.ast.comments.Comment::remove);
        shell.removeComment();
        if (shell instanceof com.github.javaparser.ast.nodeTypes.NodeWithAnnotations<?> annotated) {
            annotated.getAnnotations().clear();
        }
        return shell;
    }

    /** The member as it should appear: verbatim payload text while valid, else header from the AST + verbatim body, else pretty-printed. */
    private static String emit(BodyDeclaration<?> node, String indent) {
        String text = PayloadText.unchanged(node).orElseGet(() -> composed(node));
        return reindent(text, indent);
    }

    private static <T extends BodyDeclaration<?>> Optional<BlockStmt> blockOf(T node) {
        return DeclarationKinds.of(node).body(node);
    }

    private static <T extends BodyDeclaration<?>> void replaceBody(T node, BlockStmt body) {
        DeclarationKinds.of(node).setBody(node, body);
    }

    private static String composed(BodyDeclaration<?> node) {
        Optional<String> body = blockOf(node).flatMap(PayloadText::unchanged);
        if (body.isEmpty()) {
            return node.toString();
        }
        BodyDeclaration<?> shell = node.clone();
        replaceBody(shell, new BlockStmt());
        String header = shell.toString();
        return header.substring(0, header.lastIndexOf('{')).stripTrailing() + " " + body.get();
    }

    /** Continuation lines get the member indentation; the first line is placed by the caller. */
    private static String reindent(String text, String indent) {
        String[] lines = text.split("\\R", -1);
        java.util.Set<Integer> literal = TextBlocks.protectedLines(text);
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < lines.length; i++) {
            // D3: the first line is placed after the existing indentation; the printer's own leading
            // whitespace on it would double the indent.
            String line = i == 0 ? lines[i].stripLeading() : lines[i];
            boolean keep = i == 0 || lines[i].isBlank() || literal.contains(i);
            out.append(keep ? line : indent + line);
            if (i < lines.length - 1) {
                out.append('\n');
            }
        }
        return out.toString();
    }

    /** The whitespace in front of the line that holds {@code offset}, when that line starts with nothing else. */
    private String indentAt(int offset, String fallback) {
        int lineStart = snapshot.source.lastIndexOf('\n', offset - 1) + 1;
        String prefix = snapshot.source.substring(lineStart, offset);
        return prefix.isBlank() && !prefix.isEmpty() ? prefix : fallback;
    }

    /** The whitespace in front of the type's first member in the file; four spaces per nesting level when it has none. */
    private String indentOf(FileSnapshot.TypeState state) {
        if (!state.members().isEmpty()) {
            int start = state.members().get(0).start();
            int lineStart = snapshot.source.lastIndexOf('\n', start - 1) + 1;
            String prefix = snapshot.source.substring(lineStart, start);
            if (prefix.isBlank() && !prefix.isEmpty()) {
                return prefix;
            }
        }
        return "    ".repeat(state.depth() + 1);
    }

    private static Set<BodyDeclaration<?>> identitySet() {
        return java.util.Collections.newSetFromMap(new IdentityHashMap<>());
    }
}
