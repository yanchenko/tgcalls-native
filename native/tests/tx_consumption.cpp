#include "tx_queue.h"
#include <cassert>
#include <limits>

int main() {
    tgn::TxQueue<2> q;
    tgn::TxPcm first{}, second{}, third{}, received{};
    first.fill(1);
    second.fill(2);
    third.fill(3);
    uint64_t seq = 999;
    assert(q.consumed() == 0);
    assert(q.push(first, seq) == TGN_OK && seq == 1 && q.consumed() == 0);
    assert(q.push(second, seq) == TGN_OK && seq == 2 && q.consumed() == 0);
    assert(q.push(third, seq) == TGN_FULL && seq == 0 && q.consumed() == 0);
    assert(q.pop(received) && received == first && q.consumed() == 1);
    assert(q.push(third, seq) == TGN_OK && seq == 3 && q.consumed() == 1);
    assert(q.pop(received) && received == second && q.consumed() == 2);
    assert(q.pop(received) && received == third && q.consumed() == 3);
    assert(!q.pop(received) && q.consumed() == 3);
    assert(q.push(first, seq) == TGN_OK && seq == 4);
    q.close();
    assert(q.consumed() == 3);
    assert(!q.pop(received));
    assert(q.push(second, seq) == TGN_CLOSED && seq == 0);
    uint64_t terminal = std::numeric_limits<uint64_t>::max() - 1;
    assert(tgn::next_tx_sequence(terminal));
    assert(terminal == std::numeric_limits<uint64_t>::max());
    assert(!tgn::next_tx_sequence(terminal));
}
