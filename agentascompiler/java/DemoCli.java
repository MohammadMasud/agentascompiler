import java.util.Locale;

final class Solution {
    public static void main(String[] args) {
        if (args.length == 1 && args[0].matches("[+-]?[0-9]+")) {
            try {
                int celsius = Integer.parseInt(args[0]);
                if (celsius >= -1000000 && celsius <= 1000000) {
                    System.out.printf(Locale.ROOT, "%.1f\n", celsius * 1.8 + 32);
                    return;
                }
            } catch (NumberFormatException ignored) {
                // An out-of-range integer is invalid input.
            }
        }
        System.err.print("Usage: temperature-cli <celsius>\n");
        System.exit(2);
    }
}
