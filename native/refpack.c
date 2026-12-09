/* Descompactador RefPack (formato antigo da EA / QFS) - mesma logica de dbpf/helpers.py::decompress_old_files.
   Devolve 0 se deu certo; diferente de 0 se o dado estiver truncado ou invalido (o Python entao usa o caminho antigo). */
#include <stddef.h>
#include <stdint.h>

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT
#endif

EXPORT int refpack_decompress(const uint8_t *src, size_t src_len, uint8_t *dst, size_t dst_len)
{
    size_t in = 0, out = 0;

    while (out < dst_len) {
        size_t plain, copy, offset;
        uint8_t b0, b1, b2, b3;

        if (in >= src_len) return 1;
        b0 = src[in++];

        if (b0 <= 0x7F) {                       /* 2 bytes */
            if (in + 1 > src_len) return 1;
            b1 = src[in++];
            plain  = b0 & 0x03;
            copy   = ((b0 & 0x1C) >> 2) + 3;
            offset = ((size_t)(b0 & 0x60) << 3) + b1 + 1;
        } else if (b0 <= 0xBF) {                /* 3 bytes */
            if (in + 2 > src_len) return 1;
            b1 = src[in++]; b2 = src[in++];
            plain  = (b1 & 0xC0) >> 6;
            copy   = (b0 & 0x3F) + 4;
            offset = ((size_t)(b1 & 0x3F) << 8) + b2 + 1;
        } else if (b0 <= 0xDF) {                /* 4 bytes */
            if (in + 3 > src_len) return 1;
            b1 = src[in++]; b2 = src[in++]; b3 = src[in++];
            plain  = b0 & 0x03;
            copy   = ((size_t)(b0 & 0x0C) << 6) + b3 + 5;
            offset = ((size_t)(b0 & 0x10) << 12) + ((size_t)b1 << 8) + b2 + 1;
        } else if (b0 <= 0xFB) {                /* so texto */
            plain = ((size_t)(b0 & 0x1F) << 2) + 4;
            copy = 0; offset = 0;
        } else {                                /* fim: 0 a 3 bytes de texto */
            plain = b0 & 0x03;
            copy = 0; offset = 0;
        }

        if (plain) {
            size_t i;
            if (in + plain > src_len || out + plain > dst_len) return 2;
            for (i = 0; i < plain; i++) dst[out++] = src[in++];
        }
        if (copy) {
            size_t i;
            if (offset > out || out + copy > dst_len) return 3;
            for (i = 0; i < copy; i++, out++) dst[out] = dst[out - offset];   /* sobrepoe: byte a byte */
        }
    }
    return 0;
}
