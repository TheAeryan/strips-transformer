;;; Ferry problem

(define (problem ferry-8c-train-8615)
(:domain ferry)

(:objects 
c0 c1 c2 c3 c4 c5 c6 c7 - car
          p0 p1 p2 p3 p4 p5 p6 - port)

(:init
    (empty)
    (at c0 p4)
    (at c1 p0)
    (at c2 p1)
    (at c3 p6)
    (at c4 p0)
    (at c5 p0)
    (at c6 p0)
    (at c7 p4)
    (at-ferry p3)
)

(:goal
    (and
        (at c0 p4)
        (at c1 p6)
        (at c2 p1)
        (at c3 p1)
        (at c4 p4)
        (at c5 p6)
        (at c6 p2)
        (at c7 p0)
    )
)
)
