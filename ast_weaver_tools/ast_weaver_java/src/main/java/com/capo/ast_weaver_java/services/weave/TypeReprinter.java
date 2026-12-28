package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.ImportDeclaration;
import com.github.javaparser.ast.Node;
import com.github.javaparser.ast.body.TypeDeclaration;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * The fallback when the changes cannot be placed by range: only the top-level types (and the import
 * block) that really differ are printed; every other byte of the original - header comments,
 * untouched types, blank lines - survives. Empty when that cannot express the change.
 */
final class TypeReprinter {

    private record Edit(int start, int end, String text) {
    }

    private TypeReprinter() {
    }

    static Optional<String> render(String source, CompilationUnit original, CompilationUnit woven) {
        String eol = source.contains("\r\n") ? "\r\n" : source.indexOf('\r') >= 0 ? "\r" : "\n";
        LineIndex lines = new LineIndex(source);
        List<Edit> edits = new ArrayList<>();
        StringBuilder appended = new StringBuilder();

        if (!original.getImports().equals(woven.getImports())) {
            if (original.getImports().isEmpty()) {
                return Optional.empty();
            }
            StringBuilder block = new StringBuilder();
            for (ImportDeclaration declaration : woven.getImports()) {
                block.append(declaration.toString().strip()).append('\n');
            }
            edits.add(new Edit(start(lines, original.getImports().get(0)),
                lines.endOffset(original.getImports().get(original.getImports().size() - 1).getRange().orElseThrow()),
                block.toString().stripTrailing()));
        }

        Map<String, TypeDeclaration<?>> before = new LinkedHashMap<>();
        original.getTypes().forEach(type -> before.put(type.getNameAsString(), type));
        for (TypeDeclaration<?> type : woven.getTypes()) {
            TypeDeclaration<?> old = before.remove(type.getNameAsString());
            if (old == null) {
                appended.append('\n').append(type.toString().stripTrailing()).append('\n');
            } else if (!old.equals(type)) {
                edits.add(new Edit(start(lines, old), lines.endOffset(old.getRange().orElseThrow()),
                    type.toString().stripTrailing()));
            }
        }
        before.values().forEach(removed -> edits.add(new Edit(start(lines, removed),
            lines.endOffset(removed.getRange().orElseThrow()), "")));

        StringBuilder out = new StringBuilder(source);
        edits.sort(Comparator.comparingInt(Edit::start).reversed());
        edits.forEach(edit -> out.replace(edit.start(), edit.end(), withEol(edit.text(), eol)));
        out.append(withEol(appended.toString(), eol));
        return Optional.of(out.toString());
    }

    /** A declaration starts at its comment when it has one: the printed text carries it. */
    private static int start(LineIndex lines, Node node) {
        int own = lines.startOffset(node.getRange().orElseThrow());
        return node.getComment().flatMap(Node::getRange)
            .map(range -> Math.min(own, lines.startOffset(range))).orElse(own);
    }

    private static String withEol(String text, String eol) {
        return text.replaceAll("\\R", eol);
    }
}
