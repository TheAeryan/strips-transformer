;;; npuzzle problem 2x3
;;; positions: p1 .. p6
;;; tiles:     t1 .. t5

(define (problem npuzzle-5t-plan-init-state-100-100)
(:domain npuzzle)

(:objects
        p1 p2 p3 p4 p5 p6 - position
        t1 t2 t3 t4 t5 - tile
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
    (neighbor p4 p5)
    (neighbor p5 p2)
    (neighbor p5 p4)
    (neighbor p5 p6)
    (neighbor p6 p3)
    (neighbor p6 p5)

    (empty p2)
    (at t1 p3)
    (at t2 p6)
    (at t3 p4)
    (at t4 p5)
    (at t5 p1)
)

(:goal
    (and
        (at t1 p3)
        (at t2 p6)
        (at t3 p5)
        (at t4 p1)
        (at t5 p4)
    )
)
)
