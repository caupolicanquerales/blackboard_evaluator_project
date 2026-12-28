package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.Position;
import com.github.javaparser.Range;

import java.util.ArrayList;
import java.util.List;

/** Converts JavaParser's 1-based (line, column) positions into offsets of the source text they were parsed from. */
final class LineIndex {

    private final int[] lineStarts;
    private final int length;

    LineIndex(String source) {
        List<Integer> starts = new ArrayList<>();
        starts.add(0);
        for (int i = 0; i < source.length(); i++) {
            char c = source.charAt(i);
            boolean loneReturn = c == '\r' && (i + 1 >= source.length() || source.charAt(i + 1) != '\n');
            if (c == '\n' || loneReturn) {
                starts.add(i + 1);
            }
        }
        this.lineStarts = starts.stream().mapToInt(Integer::intValue).toArray();
        this.length = source.length();
    }

    /** Offset of the character at {@code position}. */
    int offset(Position position) {
        int line = Math.min(position.line, lineStarts.length) - 1;
        return Math.min(lineStarts[line] + position.column - 1, length);
    }

    /** Offset just past the last character of {@code range} (JavaParser's end position is inclusive). */
    int endOffset(Range range) {
        return Math.min(offset(range.end) + 1, length);
    }

    int startOffset(Range range) {
        return offset(range.begin);
    }
}
