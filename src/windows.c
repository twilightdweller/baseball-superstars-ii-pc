/* Single-window host for the recompiled Android application. The program
   chooses the screens, input responses, teams and draw order. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <windowsx.h>
#include <stdio.h>
#include "program.h"
#include "audio.h"
#include "profile_store.h"

enum { WIDTH=480, HEIGHT=320, QUEUE=64 };
static const wchar_t title[]=L"Baseball Superstars II";
typedef struct { unsigned event,x,y; } Touch;
static struct {
    BS2Program *game;
    ProfileStore *store;
    BS2Profile pending;
    uint64_t revision;
    int recovered,save_error;
    const void *image;
    DWORD image_size;
    RuntimeResource *files;
    unsigned count,head,queued;
    Touch input[QUEUE];
    uint16_t pixels[WIDTH*HEIGHT],upload[WIDTH*HEIGHT];
    unsigned blank;
    int visible;
    HDC buffer;
    HBITMAP bitmap;
    int width,height;
    Audio audio;
    int muted,com;
    uint64_t clock;
    unsigned delay;
    int stopped;
} app;

static const uint8_t *resource(int id,DWORD *size){
    HRSRC entry=FindResourceW(NULL,MAKEINTRESOURCEW(id),MAKEINTRESOURCEW(10));
    if(!entry)return NULL;
    *size=SizeofResource(NULL,entry);
    HGLOBAL block=LoadResource(NULL,entry);
    return block?LockResource(block):NULL;
}
static uint32_t u32(const uint8_t *src){
    uint32_t word;memcpy(&word,src,sizeof word);return word;
}
static int load(void){
    DWORD size=0;
    app.image=resource(101,&app.image_size);
    const uint8_t *sounds=resource(103,&size);
    if(!audio_load(&app.audio,sounds,size))return 0;
    const uint8_t *src=resource(102,&size);
    if(!app.image || !src || size<4)return 0;
    app.count=u32(src);src+=4;size-=4;
    if(!app.count || app.count>size/10)return 0;
    app.files=calloc(app.count,sizeof *app.files);
    if(!app.files)return 0;
    for(unsigned i=0;i<app.count;i++){
        if(size<8)return 0;
        uint32_t name=u32(src),bytes=u32(src+4);
        src+=8;size-=8;
        if(name<2 || name>size || !bytes || bytes>size-name || src[name-1])return 0;
        app.files[i]=(RuntimeResource){(const char *)src,src+name,bytes};
        src+=name+bytes;size-=name+bytes;
    }
    return size==0;
}
static void caption(HWND window){
    const wchar_t *status=!app.audio.master || app.audio.failed?L"Audio unavailable":
                          app.muted?L"Muted (M to unmute)":L"M mute";
    wchar_t text[160];
    swprintf_s(text,160,L"%ls%ls | %ls | F5 restart | Esc exit",title,
               app.recovered?L" | Recovered backup":L"",status);
    SetWindowTextW(window,text);
}
static RECT viewport(HWND window){
    RECT rect;
    GetClientRect(window,&rect);
    int w=rect.right,h=rect.bottom;
    if(w*HEIGHT>h*WIDTH)w=h*WIDTH/HEIGHT;
    else h=w*HEIGHT/WIDTH;
    rect.left=(rect.right-w)/2;rect.top=(rect.bottom-h)/2;
    rect.right=rect.left+w;rect.bottom=rect.top+h;
    return rect;
}
static void release_buffer(void){
    if(app.buffer)DeleteDC(app.buffer);
    if(app.bitmap)DeleteObject(app.bitmap);
    app.buffer=NULL;app.bitmap=NULL;
}
static void paint(HWND window,HDC dc){
    RECT full,box=viewport(window);
    GetClientRect(window,&full);
    int w=full.right,h=full.bottom;
    if(w<=0 || h<=0)return;
    if(!app.buffer || app.width!=w || app.height!=h){
        release_buffer();
        app.buffer=CreateCompatibleDC(dc);
        app.bitmap=CreateCompatibleBitmap(dc,w,h);
        if(!app.buffer || !app.bitmap || !SelectObject(app.buffer,app.bitmap)){
            release_buffer();return;
        }
        app.width=w;app.height=h;
        SetStretchBltMode(app.buffer,COLORONCOLOR);
    }
    /* Draw the margins offscreen. Never clear the live client between frames. */
    FillRect(app.buffer,&full,(HBRUSH)GetStockObject(BLACK_BRUSH));
    struct {BITMAPINFOHEADER header;DWORD masks[3];} info={0};
    info.header.biSize=sizeof info.header;
    info.header.biWidth=WIDTH;
    info.header.biHeight=-HEIGHT;
    info.header.biPlanes=1;
    info.header.biBitCount=16;
    info.header.biCompression=BI_BITFIELDS;
    info.masks[0]=0xf800;info.masks[1]=0x07e0;info.masks[2]=0x001f;
    int rows=StretchDIBits(app.buffer,box.left,box.top,box.right-box.left,box.bottom-box.top,
                           0,0,WIDTH,HEIGHT,app.pixels,(const BITMAPINFO *)&info,DIB_RGB_COLORS,SRCCOPY);
    if(rows && rows!=-1)BitBlt(dc,0,0,w,h,app.buffer,0,0,SRCCOPY);
}
static void stop(HWND window){
    app.stopped=1;
    audio_play(&app.audio,BS2_SOUND_STOP,0,0);
    KillTimer(window,1);
    if(GetCapture()==window)ReleaseCapture();
    if(app.save_error){
        SetWindowTextW(window,L"BS2 | Save failed. Check disk space and permissions | R retry | Esc discard and exit");
        return;
    }
    wchar_t message[160];
    uint32_t address=0;
    unsigned pc=app.game?runtime_fault(program_context(app.game),&address):0;
    swprintf_s(message,160,L"BS2 | Stopped at 0x%06X, address 0x%08X | F5 restart | Esc exit",pc,address);
    SetWindowTextW(window,message);
}
static void queue(HWND window,unsigned event,int x,int y){
    if(app.stopped)return;
    RECT box=viewport(window);
    int w=box.right-box.left,h=box.bottom-box.top;
    if(w<=0 || h<=0)return;
    x-=box.left;y-=box.top;
    if(event==BS2_TOUCH_DOWN){
        if(x<0 || y<0 || x>=w || y>=h)return;
        SetCapture(window);
    }else if(GetCapture()!=window)return;
    if(event==BS2_TOUCH_UP)ReleaseCapture();
    x=max(0,min(x,w-1));y=max(0,min(y,h-1));
    Touch t={event,(unsigned)(x*WIDTH/w),(unsigned)(y*HEIGHT/h)};
    unsigned pos=(app.head+app.queued)%QUEUE;
    unsigned prev=(pos+QUEUE-1)%QUEUE;
    if(event==BS2_TOUCH_MOVE && app.queued && app.input[prev].event==event){
        app.input[prev]=t;
    }else if(app.queued<QUEUE){
        app.input[pos]=t;
        app.queued++;
    }else stop(window);
}
static int checkpoint(void){
    uint64_t revision=program_revision(app.game);
    if(revision==app.revision)return 1;
    int result=bs2_program_save(app.game,&app.pending);
    if(result)return result>0; /* Defer until every output stream has closed. */
    app.save_error=!bs2_store_commit(app.store,&app.pending);
    if(app.save_error)return 0;
    app.revision=revision;
    return 1;
}
static int tick(void){
    if(app.queued){
        Touch t=app.input[app.head];
        app.head=(app.head+1)%QUEUE;app.queued--;
        if(bs2_program_touch(app.game,t.event,t.x,t.y))return 0;
    }
    if(bs2_program_render(app.game,app.clock,app.upload,WIDTH*HEIGHT))return 0;
    /* Three loading transitions in Exhibition upload two blank frames.
       Hold the last visible screen briefly, without skipping game ticks. */
    unsigned j=0;
    while(j<WIDTH*HEIGHT && !app.upload[j])j++;
    if(j<WIDTH*HEIGHT){
        app.visible=1;app.blank=0;
        memcpy(app.pixels,app.upload,sizeof app.pixels);
    }else if(app.visible && app.blank<2)app.blank++;
    else memset(app.pixels,0,sizeof app.pixels);
    unsigned fps=program_speed(app.game);
    if(!fps || fps>1000)return 0;
    app.delay=1000/fps;
    app.clock+=app.delay;
    return !app.visible || checkpoint();
}
static void restart(HWND window){
    KillTimer(window,1);
    if(GetCapture()==window)ReleaseCapture();
    SetWindowTextW(window,L"Baseball Superstars II | Starting...");
    bs2_program_close(app.game);
    audio_close(&app.audio);
    if(app.com && audio_open(&app.audio))audio_mute(&app.audio,app.muted || IsIconic(window));
    app.queued=app.head=0;app.stopped=0;
    app.blank=0;app.visible=0;
    FILETIME ft;
    GetSystemTimeAsFileTime(&ft);
    app.clock=(((uint64_t)ft.dwHighDateTime<<32)|ft.dwLowDateTime)/10000-11644473600000ULL;
    app.revision=0;
    app.game=bs2_program_open(app.image,app.image_size,app.files,app.count,0,app.clock,bs2_store_current(app.store));
    bs2_program_set_sound(app.game,audio_play,&app.audio);
    if(!app.game || bs2_program_start(app.game,WIDTH,HEIGHT)){stop(window);return;}
    /* Android owns the initial loading overlay. Execute its underlying
       frames without delaying the window on empty texture uploads. */
    for(int i=0;i<150;i++){
        if(!tick()){stop(window);return;}
        if(app.visible)break;
    }
    caption(window);
    InvalidateRect(window,NULL,FALSE);
    if(!SetTimer(window,1,app.delay,NULL))stop(window);
}
static LRESULT CALLBACK receive(HWND window,UINT msg,WPARAM key,LPARAM value){
    switch(msg){
    case WM_TIMER:{
        if(app.stopped || IsIconic(window))return 0;
        unsigned last=app.delay;
        int failed=app.audio.failed;
        if(!tick()){stop(window);return 0;}
        if(program_offline_request(app.game)){
            /* The original registration screen waits for a service response.
               Don't strand the player behind an invisible Android dialog. */
            KillTimer(window,1);
            app.stopped=1;
            audio_play(&app.audio,BS2_SOUND_STOP,0,0);
            MessageBoxW(window,L"This feature requires the original online service. "
                        L"No data was sent. Select OK to return to the main menu.",
                        title,MB_OK|MB_ICONINFORMATION);
            restart(window);
            return 0;
        }
        if(!failed && app.audio.failed)caption(window);
        if(app.delay!=last && !SetTimer(window,1,app.delay,NULL))stop(window);
        InvalidateRect(window,NULL,FALSE);
        return 0;
    }
    case WM_LBUTTONDOWN:case WM_LBUTTONUP:case WM_MOUSEMOVE:
        queue(window,msg==WM_LBUTTONDOWN?BS2_TOUCH_DOWN:msg==WM_LBUTTONUP?BS2_TOUCH_UP:BS2_TOUCH_MOVE,
              GET_X_LPARAM(value),GET_Y_LPARAM(value));
        return 0;
    case WM_KEYDOWN:
        if(key==VK_ESCAPE)DestroyWindow(window);
        else if(key=='R' && app.save_error && checkpoint()){
            app.stopped=0;
            audio_mute(&app.audio,app.muted || IsIconic(window));
            caption(window);
            if(!SetTimer(window,1,app.delay,NULL))stop(window);
        }
        else if(key==VK_F5 && !app.save_error && !(value&(1L<<30)))restart(window);
        else if(key=='M' && !app.stopped && !(value&(1L<<30))){
            app.muted=!app.muted;
            audio_mute(&app.audio,app.muted || IsIconic(window));
            caption(window);
        }
        return 0;
    case WM_SIZE:
        audio_mute(&app.audio,app.muted || key==SIZE_MINIMIZED);
        return 0;
    case WM_ERASEBKGND:return 1;
    case WM_PRINTCLIENT:paint(window,(HDC)key);return 0;
    case WM_PAINT:{
        PAINTSTRUCT ps;
        HDC dc=BeginPaint(window,&ps);
        paint(window,dc);EndPaint(window,&ps);return 0;
    }
    case WM_DESTROY:KillTimer(window,1);PostQuitMessage(0);return 0;
    }
    return DefWindowProcW(window,msg,key,value);
}
int WINAPI WinMain(HINSTANCE instance,HINSTANCE previous,LPSTR args,int show){
    (void)previous;
    app.muted=!strcmp(args,"--mute");
    SetProcessDPIAware();
    WNDCLASSW wc={0};
    wc.style=CS_HREDRAW|CS_VREDRAW;
    wc.lpfnWndProc=receive;wc.hInstance=instance;wc.hCursor=LoadCursorW(NULL,MAKEINTRESOURCEW(32512));
    wc.hIcon=LoadIconW(instance,MAKEINTRESOURCEW(1));
    wc.lpszClassName=L"BaseballSuperstarsII";
    if(!RegisterClassW(&wc) || !load()){free(app.files);return 1;}
    int result=bs2_store_open(&app.store);
    if(!app.store){
        const wchar_t *message=result==STORE_BUSY?L"This profile is already open in another window.":
            result==STORE_INVALID?L"No valid save remains. Back up the profile directory and restore a working copy.":
            L"Cannot open the save directory. Check your Local AppData folder or BS2_PROFILE_DIR.";
        MessageBoxW(NULL,message,title,MB_ICONERROR);
        free(app.files);return 1;
    }
    app.recovered=result==STORE_RECOVERED;
    RECT size={0,0,WIDTH*2,HEIGHT*2};
    AdjustWindowRect(&size,WS_OVERLAPPEDWINDOW,FALSE);
    HWND window=CreateWindowW(wc.lpszClassName,title,WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,
        size.right-size.left,size.bottom-size.top,NULL,NULL,instance,NULL);
    if(!window){bs2_store_close(app.store);free(app.files);return 1;}
    app.com=SUCCEEDED(CoInitializeEx(NULL,COINIT_MULTITHREADED));
    restart(window);
    ShowWindow(window,show);
    MSG message;
    int status;
    while((status=GetMessageW(&message,NULL,0,0))>0){
        TranslateMessage(&message);DispatchMessageW(&message);
    }
    bs2_program_close(app.game);
    bs2_store_close(app.store);
    audio_close(&app.audio);
    if(app.com)CoUninitialize();
    release_buffer();
    free(app.files);
    return status<0 || app.stopped?1:0;
}
