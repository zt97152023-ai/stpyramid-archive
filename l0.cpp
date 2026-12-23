// Single-threaded lossless RGB8 tiles. No inter-tile dictionary or source cache.
#include <jxl/encode.h>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <new>
#include <array>
#include <cstring>

namespace {
struct alignas(64) Block { Block* next; size_t size; };
constexpr size_t CAP = 32u << 20;
struct Pool {
    std::array<Block*, 1024> slots{};
    size_t cached = 0;
    static unsigned slot(size_t n) { return unsigned(((n >> 4) * 2654435761U) & 1023); }
    static void* get(void* ctx, size_t n) noexcept {
        auto& pool=*static_cast<Pool*>(ctx);
        if (n > SIZE_MAX - 128) return nullptr;
        n=(n+63)&~size_t(63);
        auto** p=&pool.slots[slot(n)];
        while (*p && (*p)->size!=n) p=&(*p)->next;
        Block* b=*p;
        if(b){*p=b->next;pool.cached-=n+sizeof(Block);}
        else {
            void* fresh=_aligned_malloc(n+sizeof(Block),64);
            if(!fresh)return nullptr;
            b=new(fresh) Block{nullptr,n};
        }
        return b+1;
    }
    static void put(void* ctx,void* ptr) noexcept {
        if(!ptr)return;
        auto& pool=*static_cast<Pool*>(ctx);
        auto* b=static_cast<Block*>(ptr)-1;
        if (b->size+sizeof(Block)>CAP-pool.cached){_aligned_free(b);return;}
        Block*& head=pool.slots[slot(b->size)];
        b->next=head;head=b;pool.cached+=b->size+sizeof(Block);
    }
    ~Pool(){for(auto h:slots)while(h){auto next=h->next;_aligned_free(h);h=next;}}
};
struct Session {
    Pool pool;
    JxlMemoryManager mem{&pool, Pool::get, Pool::put};
    JxlEncoder* enc;
    explicit Session(bool reuse):enc(JxlEncoderCreate(reuse ? &mem : nullptr)){}
    ~Session(){if(enc)JxlEncoderDestroy(enc);}
};
}
#define EXPORT extern "C" __declspec(dllexport)
EXPORT void* l0_open(int pool) {
    auto* s=new(std::nothrow) Session(pool!=0);
    if(!s || !s->enc){delete s;return nullptr;}return s;
}
EXPORT void l0_close(void* s) {delete static_cast<Session*>(s);}
EXPORT uint32_t l0_version() {return JxlEncoderVersion();}
EXPORT int l0_frame(void* context,const uint8_t* rgb,int w,int h,uint8_t* out,size_t cap) {
    if(!context||!rgb||!out||w<=0||h<=0||w>256||h>256||cap==0||cap>16777216)return -1;
    auto* enc=static_cast<Session*>(context)->enc;
    JxlEncoderReset(enc);
    JxlBasicInfo x;JxlEncoderInitBasicInfo(&x);
    x.xsize=w;x.ysize=h;x.bits_per_sample=8;x.num_color_channels=3;x.uses_original_profile=JXL_TRUE;
    JxlColorEncoding color{};JxlColorEncodingSetToSRGB(&color,JXL_FALSE);
    if(JxlEncoderSetBasicInfo(enc,&x)!=JXL_ENC_SUCCESS ||
       JxlEncoderSetColorEncoding(enc,&color)!=JXL_ENC_SUCCESS ||
       JxlEncoderUseContainer(enc,JXL_FALSE)!=JXL_ENC_SUCCESS)return -2;
    auto* f=JxlEncoderFrameSettingsCreate(enc,nullptr);
    if(!f || JxlEncoderSetFrameLossless(f,JXL_TRUE)!=JXL_ENC_SUCCESS ||
       JxlEncoderFrameSettingsSetOption(f,JXL_ENC_FRAME_SETTING_EFFORT,7)!=JXL_ENC_SUCCESS)return -3;
    JxlFrameHeader frame;JxlEncoderInitFrameHeader(&frame);frame.duration=1;
    JxlPixelFormat fmt{3,JXL_TYPE_UINT8,JXL_NATIVE_ENDIAN,0};
    if(JxlEncoderSetFrameHeader(f,&frame)!=JXL_ENC_SUCCESS ||
       JxlEncoderAddImageFrame(f,&fmt,rgb,size_t(w)*h*3)!=JXL_ENC_SUCCESS)return -4;
    JxlEncoderCloseInput(enc);
    size_t remain=cap;
    if(JxlEncoderProcessOutput(enc,&out,&remain)!=JXL_ENC_SUCCESS)return -5;
    return static_cast<int>(cap-remain);
}
