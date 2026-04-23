;;; npuzzle problem 3x3
;;; positions: p1 .. p9
;;; tiles:     t1 .. t8

(define (problem npuzzle-8t-plan-init-state-100-100)
(:domain npuzzle)

(:objects
        p1 p2 p3 p4 p5 p6 p7 p8 p9 - position
        t1 t2 t3 t4 t5 t6 t7 t8 - tile
)

(:init
    (neighbor p1 p4)
    (neighbor p1 p2)
    (neighbor p2 p5)
    (neighbor p2 p1)
    (neighbor p2 p3)
    (neighbor p3 p6)
    (neighbor p3 p2)
    (neighbor p4 p1)
    (neighbor p4 p7)
    (neighbor p4 p5)
    (neighbor p5 p2)
    (neighbor p5 p8)
    (neighbor p5 p4)
    (neighbor p5 p6)
    (neighbor p6 p3)
    (neighbor p6 p9)
    (neighbor p6 p5)
    (neighbor p7 p4)
    (neighbor p7 p8)
    (neighbor p8 p5)
    (neighbor p8 p7)
    (neighbor p8 p9)
    (neighbor p9 p6)
    (neighbor p9 p8)

    (empty p4)
    (at t1 p2)
    (at t2 p3)
    (at t3 p8)
    (at t4 p7)
    (at t5 p9)
    (at t6 p6)
    (at t7 p5)
    (at t8 p1)
)

(:goal
    (and
        (at t1 p1)
        (at t2 p2)
        (at t3 p7)
        (at t4 p5)
        (at t5 p6)
        (at t6 p3)
        (at t7 p8)
        (at t8 p9)
    )
)
)
