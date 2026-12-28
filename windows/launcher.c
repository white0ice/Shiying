#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>

typedef int (__cdecl *PythonMain)(int, wchar_t **);
int WINAPI WinMain(HINSTANCE a,HINSTANCE b,LPSTR c,int show) {
    wchar_t exe[32768], dir[32768], library[32768], script[32768];
    DWORD n=GetModuleFileNameW(NULL,exe,32768);
    if (!n || n>=32748) goto fail;
    wcscpy(dir,exe);
    wchar_t *end=wcsrchr(dir,L'\\');
    if(!end) goto fail;
    *end=0;
    if(!SetCurrentDirectoryW(dir)) goto fail;
    wcscpy(library,dir); wcscat(library,L"\\python313.dll");
    wcscpy(script,dir); wcscat(script,L"\\app.py");
    if(GetFileAttributesW(script)==INVALID_FILE_ATTRIBUTES) goto fail;
    HMODULE lib=LoadLibraryExW(library,NULL,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
    PythonMain run=lib?(PythonMain)GetProcAddress(lib,"Py_Main"):NULL;
    if(run) {
        wchar_t *args[]={exe,L"-IBS",script,NULL};
        int code=run(3,args);
        if(!code) return 0;
    }
fail:
    MessageBoxW(NULL,L"拾影未能启动，请检查安装文件是否完整，或重新安装。",L"拾影",MB_ICONERROR|MB_OK);
    return 1;
}
