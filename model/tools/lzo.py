def lzo1x_decompress(src, out_len):
    dst = bytearray()
    ip = 0
    n = len(src)

    def copy_match(m_pos, length):
        for _ in range(length):
            dst.append(dst[m_pos])
            m_pos += 1

    state = 'loop'
    t = src[0]
    if t > 17:
        ip = 1
        t -= 17
        dst += src[ip:ip + t]; ip += t
        if t < 4:
            state = 'match_next_t'  # t literals already copied, next is match
            t = src[ip]; ip += 1
            state = 'match'
        else:
            state = 'first_literal_run'
    while True:
        if state == 'loop':
            t = src[ip]; ip += 1
            if t >= 16:
                state = 'match'; continue
            if t == 0:
                while src[ip] == 0:
                    t += 255; ip += 1
                t += 15 + src[ip]; ip += 1
            dst += src[ip:ip + t + 3]; ip += t + 3
            state = 'first_literal_run'
            continue
        if state == 'first_literal_run':
            t = src[ip]; ip += 1
            if t >= 16:
                state = 'match'; continue
            m_pos = len(dst) - (1 + 0x0800) - (t >> 2) - (src[ip] << 2); ip += 1
            copy_match(m_pos, 3)
            state = 'match_done'; continue
        if state == 'match':
            if t >= 64:
                m_pos = len(dst) - 1 - ((t >> 2) & 7) - (src[ip] << 3); ip += 1
                t = (t >> 5) - 1
                copy_match(m_pos, t + 2)
            elif t >= 32:
                t &= 31
                if t == 0:
                    while src[ip] == 0:
                        t += 255; ip += 1
                    t += 31 + src[ip]; ip += 1
                m_pos = len(dst) - 1 - ((src[ip] | (src[ip + 1] << 8)) >> 2); ip += 2
                copy_match(m_pos, t + 2)
            elif t >= 16:
                m_pos = len(dst) - ((t & 8) << 11)
                t &= 7
                if t == 0:
                    while src[ip] == 0:
                        t += 255; ip += 1
                    t += 7 + src[ip]; ip += 1
                m_pos -= (src[ip] | (src[ip + 1] << 8)) >> 2; ip += 2
                if m_pos == len(dst):
                    return bytes(dst)
                m_pos -= 0x4000
                copy_match(m_pos, t + 2)
            else:
                m_pos = len(dst) - 1 - (t >> 2) - (src[ip] << 2); ip += 1
                copy_match(m_pos, 2)
            state = 'match_done'; continue
        if state == 'match_done':
            t = src[ip - 2] & 3
            if t == 0:
                state = 'loop'; continue
            dst += src[ip:ip + t]; ip += t
            t = src[ip]; ip += 1
            state = 'match'; continue
