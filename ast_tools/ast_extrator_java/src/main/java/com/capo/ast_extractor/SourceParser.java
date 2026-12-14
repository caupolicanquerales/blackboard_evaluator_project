package com.capo.ast_extractor;

import com.github.javaparser.JavaParser;
import com.github.javaparser.ParseResult;
import com.github.javaparser.ParserConfiguration;
import com.github.javaparser.ast.CompilationUnit;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;

/**
 * One JavaParser per invocation, with its own configuration: records and `instanceof` patterns
 * are the generated project's baseline, so the language level is the newest. No global state.
 */
final class SourceParser {

    private final JavaParser parser = new JavaParser(
        new ParserConfiguration().setLanguageLevel(ParserConfiguration.LanguageLevel.BLEEDING_EDGE));

    CompilationUnit parse(Path file, ErrorCode missingCode, String missingWhat) {
        String source;
        try {
            source = Files.readString(file, StandardCharsets.UTF_8);
        } catch (NoSuchFileException missing) {
            throw new ExtractionException(missingCode, missingWhat + " not found: " + file);
        } catch (IOException ex) {
            throw new ExtractionException(ErrorCode.IO_ERROR, "cannot read " + file + ": " + ex.getMessage(), ex);
        }
        ParseResult<CompilationUnit> result = parser.parse(source);
        if (!result.isSuccessful() || result.getResult().isEmpty()) {
            String first = result.getProblems().isEmpty() ? "unknown parse problem"
                : result.getProblems().get(0).getVerboseMessage();
            throw new ExtractionException(ErrorCode.SOURCE_UNPARSEABLE,
                "cannot parse " + file + " (" + result.getProblems().size() + " problem(s); first: " + first + ")");
        }
        return result.getResult().get();
    }
}
