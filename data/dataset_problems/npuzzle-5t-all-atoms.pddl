;;; npuzzle problem 2x3
;;; positions: p1 .. p6
;;; tiles:     t1 .. t5

(define (problem npuzzle-5t)
(:domain npuzzle)

(:objects
        p1 p2 p3 p4 p5 p6 - position
        t1 t2 t3 t4 t5 - tile
)

(:init
    (empty p1)
    (empty p2)
    (empty p3)
    (empty p4)
    (empty p5)
    (empty p6)
    (at t1 p1)
    (at t1 p2)
    (at t1 p3)
    (at t1 p4)
    (at t1 p5)
    (at t1 p6)
    (at t2 p1)
    (at t2 p2)
    (at t2 p3)
    (at t2 p4)
    (at t2 p5)
    (at t2 p6)
    (at t3 p1)
    (at t3 p2)
    (at t3 p3)
    (at t3 p4)
    (at t3 p5)
    (at t3 p6)
    (at t4 p1)
    (at t4 p2)
    (at t4 p3)
    (at t4 p4)
    (at t4 p5)
    (at t4 p6)
    (at t5 p1)
    (at t5 p2)
    (at t5 p3)
    (at t5 p4)
    (at t5 p5)
    (at t5 p6)
)

(:goal
    (and)
)
)
