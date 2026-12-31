#include "tx_queue.h"
#include <cassert>
#include <limits>

static void purge_preserves_consumption_and_retires_old_generation() {
    tgn::TxQueue<3> q;
    tgn::TxPcm first{}, second{}, third{}, received{};
    first.fill(1);
    second.fill(2);
    third.fill(3);
    tgn_tx_position tx{};
    assert(q.progress().generation == 1 && q.progress().sequence == 0);
    assert(q.push_tagged(1, first, tx) == TGN_OK &&
           tx.generation == 1 && tx.sequence == 1);
    assert(q.push_tagged(1, second, tx) == TGN_OK && tx.sequence == 2);
    assert(q.pop(received) && received == first);
    tgn_tx_purge_result purge{};
    assert(q.purge(1, purge) == TGN_OK && purge.generation == 2 &&
           purge.previous_consumed == 1 && purge.discarded == 1);
    assert(q.progress().generation == 2 && q.progress().sequence == 0);
    assert(!q.pop(received));
    assert(q.purge(1, purge) == TGN_STALE && purge.generation == 0);
    assert(q.push_tagged(1, second, tx) == TGN_STALE && tx.sequence == 0);
    uint64_t legacy = 999;
    assert(q.push(second, legacy) == TGN_STALE && legacy == 0);
    assert(q.legacy_consumed(legacy) == TGN_STALE && legacy == 0);
    assert(q.push_tagged(2, third, tx) == TGN_OK &&
           tx.generation == 2 && tx.sequence == 1);
    assert(q.progress().sequence == 0);
    assert(q.pop(received) && received == third && q.progress().sequence == 1);
    assert(!q.pop(received));
    q.close();
    assert(q.purge(2, purge) == TGN_CLOSED && purge.generation == 0);
    assert(q.push_tagged(2, first, tx) == TGN_CLOSED && tx.sequence == 0);
}

int main() {
    purge_preserves_consumption_and_retires_old_generation();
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
