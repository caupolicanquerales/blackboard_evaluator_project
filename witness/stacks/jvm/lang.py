"""Java/JVM language constants."""
import re

# the JVM package grammar: search form, then the anchored full-line form
PACKAGE_REGEX = r"package ([\w.]+);"
PACKAGE_MATCH = r"^\s*package\s+([\w.]+)\s*;"
MARKERS = ("pom.xml", "build.gradle", "build.gradle.kts")

JAVA_LANG_NAMES = {
    "String", "Integer", "Long", "Double", "Float", "Boolean", "Byte", "Short", "Character",
    "Object", "Class", "System", "Thread", "Runnable", "Iterable", "Exception", "RuntimeException",
    "Error", "Number", "Math", "Void", "StringBuilder", "StringBuffer", "Comparable", "Enum", "Record",
    "Throwable", "CharSequence", "Cloneable", "AutoCloseable", "StackTraceElement", "Package",
    "NoSuchMethodException",
    # Complete java.lang throwable inventory: reflection signature tests write
    # `throws NoSuchFieldException` / `catch (AssertionError` against these built-ins.
    "AbstractMethodError", "ArithmeticException", "ArrayIndexOutOfBoundsException",
    "ArrayStoreException", "AssertionError", "BootstrapMethodError", "ClassCastException",
    "ClassNotFoundException", "CloneNotSupportedException", "DataFormatError",
    "DuplicateFormatFlagsException", "EnumConstantNotPresentException",
    "ExceptionInInitializerError", "IllegalAccessError", "IllegalAccessException",
    "IllegalArgumentException", "IllegalFormatException", "IllegalMonitorStateException",
    "IllegalStateException", "IllegalThreadStateException", "IncompatibleClassChangeError",
    "IndexOutOfBoundsException", "InstantiationException", "InterruptedException",
    "LayerNotFoundException", "NegativeArraySizeException", "NoClassDefFoundError",
    "NoSuchFieldError", "NoSuchFieldException", "NoSuchMethodError", "NullPointerException",
    "NumberFormatException", "ReflectiveOperationException", "SecurityException",
    "StackOverflowError", "TypeNotPresentException", "UndeclaredThrowableException",
    "UnknownError", "UnsupportedOperationException", "VerifyError",
}

JDK_TYPES = {
    "UUID": "java.util", "List": "java.util", "Map": "java.util", "Set": "java.util",
    "Optional": "java.util", "Arrays": "java.util", "Collections": "java.util",
    "LocalDate": "java.time", "LocalDateTime": "java.time", "ZoneId": "java.time",
    "Instant": "java.time", "ChronoUnit": "java.time", "Duration": "java.time",
    "BigDecimal": "java.math", "Collectors": "java.util.stream", "Stream": "java.util.stream",
}

# The static lists above are SEEDS, never the truth: hand-enumerating a language's
# vocabulary never converges. The authoritative inventory is derived ONCE from the installed
# JDK's module filesystem (jrt:) and cached; every consumer of JAVA_LANG_NAMES gets
# the derived superset. No JDK or a failed probe falls back to the seed silently -
# worst case returns to the pre-probe behavior, never a false gap.
_JLANG_PROBE = '''
import java.net.URI;
import java.nio.file.FileSystem;
import java.nio.file.FileSystems;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.stream.Stream;

public class JLangTypes {
    public static void main(String[] args) throws Exception {
        FileSystem fs = FileSystems.getFileSystem(URI.create("jrt:/"));
        try (Stream<Path> s = Files.list(fs.getPath("/modules/java.base/java/lang"))) {
            s.map(p -> p.getFileName().toString())
             .filter(n -> n.endsWith(".class") && !n.contains("$"))
             .map(n -> n.substring(0, n.length() - 6))
             .sorted()
             .forEach(System.out::println);
        }
    }
}
'''

_REPAIR_STATE = {}   # str(root) -> tree fingerprint the last repair pass ran on

_JAVA_NON_CODE = re.compile(
    r'"""(?:[^\\]|\\.)*?"""'          # text blocks
    r'|"(?:[^"\\\n]|\\.)*"'           # string literals
    r"|'(?:[^'\\\n]|\\.)*'"           # char literals
    r'|//[^\n]*'                      # line comments
    r'|/\*.*?\*/', re.S)               # block comments
