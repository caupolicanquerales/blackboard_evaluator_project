package com.capo.ast_weaver_java.services.weave;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** The byte-level conventions of an existing file that a re-rendered source must keep: encoding, BOM and line endings. */
public final class FileStyle {

    public static final char BOM = '\uFEFF';

    private FileStyle() {
    }

    /** Strict UTF-8 read: a file in another encoding is reported by name instead of failing as a bare I/O error. */
    public static String readUtf8(Path file) throws IOException {
        byte[] bytes = Files.readAllBytes(file);
        try {
            return StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes)).toString();
        } catch (CharacterCodingException notUtf8) {
            throw new WeaveException(ErrorCode.TARGET_UNPARSEABLE, "Target file is not valid UTF-8 (the weaver reads"
                + " and writes UTF-8 only): " + file, notUtf8);
        }
    }

    /** The text without a leading BOM (the parser must never see it). */
    public static String withoutBom(String source) {
        return !source.isEmpty() && source.charAt(0) == BOM ? source.substring(1) : source;
    }

    /**
     * {@code rendered} re-dressed in the style of {@code previous}. Line endings are decided
     * per line: a line that already existed keeps the ending it had (so text blocks and
     * mixed-ending files stay byte-identical); only newly inserted lines take the file's
     * dominant ending. Unchanged when there is no previous file.
     */
    public static String restore(String rendered, String previous) {
        if (previous == null) {
            return rendered;
        }
        String text = previous.contains("\r\n") ? withEndings(rendered, previous) : rendered;
        return !previous.isEmpty() && previous.charAt(0) == BOM && !text.startsWith(String.valueOf(BOM))
            ? BOM + text : text;
    }

    private static String withEndings(String rendered, String previous) {
        Map<String, Deque<String>> endingsByLine = new HashMap<>();
        int crlf = 0;
        int lf = 0;
        for (String line : lines(previous)) {
            String ending = endingOf(line);
            if ("\r\n".equals(ending)) {
                crlf++;
            } else if ("\n".equals(ending)) {
                lf++;
            }
            endingsByLine.computeIfAbsent(strip(line), key -> new ArrayDeque<>()).add(ending);
        }
        String dominant = crlf >= lf ? "\r\n" : "\n";
        StringBuilder out = new StringBuilder();
        String normalized = rendered.replace("\r\n", "\n");
        java.util.Set<Integer> literal = TextBlocks.protectedLines(normalized);
        List<String> renderedLines = lines(normalized);
        for (int i = 0; i < renderedLines.size(); i++) {
            String line = renderedLines.get(i);
            String content = strip(line);
            Deque<String> known = endingsByLine.get(content);
            String ending;
            if (endingOf(line).isEmpty()) {
                ending = "";
            } else if (known != null && !known.isEmpty()) {
                ending = known.poll();
            } else {
                // D4: a line NEW inside a text block keeps the LF its payload spelled: the literal's raw text
                // must not change on the first weave, or the next weave sees a different literal.
                ending = literal.contains(i) ? "\n" : dominant;
            }
            out.append(content).append(ending);
        }
        return out.toString();
    }

    private static List<String> lines(String text) {
        List<String> lines = new ArrayList<>();
        int start = 0;
        for (int i = 0; i < text.length(); i++) {
            if (text.charAt(i) == '\n') {
                lines.add(text.substring(start, i + 1));
                start = i + 1;
            }
        }
        if (start < text.length()) {
            lines.add(text.substring(start));
        }
        return lines;
    }

    private static String endingOf(String line) {
        return line.endsWith("\r\n") ? "\r\n" : line.endsWith("\n") ? "\n" : "";
    }

    private static String strip(String line) {
        return line.substring(0, line.length() - endingOf(line).length());
    }
}
