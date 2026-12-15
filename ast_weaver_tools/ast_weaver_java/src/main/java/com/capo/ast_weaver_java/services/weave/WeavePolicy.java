package com.capo.ast_weaver_java.services.weave;

import java.util.regex.Pattern;

/**
 * Project conventions the weaver applies on top of the Java language rules. The defaults are
 * the Blackboard conventions; every one can be changed per invocation (CLI flags
 * {@code --default-visibility}, {@code --source-root-pattern}).
 *
 * @param defaultPublic     a payload method/constructor spelled without visibility is made
 *                          {@code public} (frozen tests consume members across packages);
 *                          {@code false} keeps Java's package-private default
 * @param sourceRootPattern regex locating the source root in a normalized ('/') target path;
 *                          the directories after the match are the package of a new file
 */
public record WeavePolicy(boolean defaultPublic, String sourceRootPattern) {

    public static final String MAVEN_GRADLE_ROOT = "(?:^|/)src/[^/]+/java/";

    public static final WeavePolicy DEFAULT = new WeavePolicy(true, MAVEN_GRADLE_ROOT);

    public WeavePolicy {
        sourceRootPattern = sourceRootPattern == null || sourceRootPattern.isBlank()
            ? MAVEN_GRADLE_ROOT : sourceRootPattern;
        Pattern.compile(sourceRootPattern);
    }

    public Pattern sourceRoot() {
        return Pattern.compile(sourceRootPattern);
    }
}
