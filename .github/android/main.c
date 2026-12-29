/* The program the app starts: Python running app.py. Android runs only files from the app's library folder, so Python cannot be
   started as "python app.py" from the unpacked files; and with app.py built in, sys.executable with --gallery-dl is gallery-dl, as in
   the other standalone builds (sources/_gdl.py). */
#include <Python.h>
#include <stdlib.h>

int main(int argc, char **argv) {
    char *app = getenv("SOURCERER_APP"), **args = calloc(argc + 2, sizeof(char *));
    if (!app || !args) return 2;
    args[0] = argv[0];
    args[1] = app;
    for (int i = 1; i < argc; i++) args[i + 1] = argv[i];
    return Py_BytesMain(argc + 1, args);
}
